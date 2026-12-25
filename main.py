import os, json, asyncio
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect, Header
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, Integer, BigInteger, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from passlib.context import CryptContext
from jose import jwt, JWTError

DATABASE_URL=os.getenv('DATABASE_URL','').strip()
JWT_SECRET=os.getenv('JWT_SECRET','').strip()
if not DATABASE_URL: raise RuntimeError('DATABASE_URL is required (Render PostgreSQL).')
if len(JWT_SECRET)<32: raise RuntimeError('JWT_SECRET must contain at least 32 characters.')
if DATABASE_URL.startswith('postgres://'): DATABASE_URL=DATABASE_URL.replace('postgres://','postgresql://',1)
engine=create_engine(DATABASE_URL,pool_pre_ping=True)
SessionLocal=sessionmaker(bind=engine,autoflush=False,autocommit=False)
pwd=CryptContext(schemes=['bcrypt'],deprecated='auto')
class Base(DeclarativeBase): pass
class User(Base):
 __tablename__='users'
 id:Mapped[int]=mapped_column(Integer,primary_key=True)
 username:Mapped[str]=mapped_column(String(24),unique=True,index=True)
 password_hash:Mapped[str]=mapped_column(String(255))
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Player(Base):
 __tablename__='players'
 user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),primary_key=True)
 display_name:Mapped[str]=mapped_column(String(32),default='')
 city_name:Mapped[str]=mapped_column(String(48),default='')
 level:Mapped[int]=mapped_column(Integer,default=1)
 coins:Mapped[int]=mapped_column(BigInteger,default=1000)
 wood:Mapped[int]=mapped_column(BigInteger,default=100)
 stone:Mapped[int]=mapped_column(BigInteger,default=100)
 state_json:Mapped[str]=mapped_column(Text,default='{}')
 updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc))
class Friendship(Base):
 __tablename__='friendships'
 id:Mapped[int]=mapped_column(Integer,primary_key=True)
 user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
 friend_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
 status:Mapped[str]=mapped_column(String(16),default='pending')
 __table_args__=(UniqueConstraint('user_id','friend_id'),)
class Alliance(Base):
 __tablename__='alliances'
 id:Mapped[int]=mapped_column(Integer,primary_key=True)
 name:Mapped[str]=mapped_column(String(48),unique=True)
 leader_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class AllianceMember(Base):
 __tablename__='alliance_members'
 id:Mapped[int]=mapped_column(Integer,primary_key=True)
 alliance_id:Mapped[int]=mapped_column(ForeignKey('alliances.id',ondelete='CASCADE'),index=True)
 user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),unique=True)
 role:Mapped[str]=mapped_column(String(16),default='member')
class ChatMessage(Base):
 __tablename__='chat_messages'
 id:Mapped[int]=mapped_column(Integer,primary_key=True)
 room:Mapped[str]=mapped_column(String(64),index=True)
 user_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 username:Mapped[str]=mapped_column(String(24))
 message:Mapped[str]=mapped_column(String(500))
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
@asynccontextmanager
async def lifespan(app):
 Base.metadata.create_all(engine)
 yield
app=FastAPI(title='Ville des Gangsters API',version='0.1.0',lifespan=lifespan)
def get_db():
 db=SessionLocal()
 try: yield db
 finally: db.close()
class AuthBody(BaseModel):
 username:str=Field(min_length=3,max_length=24,pattern=r'^[A-Za-z0-9_]+$')
 password:str=Field(min_length=10,max_length=128)
class ProfileBody(BaseModel):
 display_name:str=Field(min_length=1,max_length=32)
 city_name:str=Field(min_length=1,max_length=48)
class StateBody(BaseModel): state:dict=Field(default_factory=dict)
class FriendBody(BaseModel): username:str=Field(min_length=3,max_length=24)
class AllianceBody(BaseModel): name:str=Field(min_length=3,max_length=48)
def create_token(uid):
 now=datetime.now(timezone.utc)
 return jwt.encode({'sub':str(uid),'iat':now,'exp':now+timedelta(minutes=int(os.getenv('TOKEN_MINUTES','60')))},JWT_SECRET,algorithm='HS256')
def current_user(authorization:Optional[str]=Header(default=None),db:Session=Depends(get_db)):
 if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Bearer token required')
 try: uid=int(jwt.decode(authorization[7:],JWT_SECRET,algorithms=['HS256'])['sub'])
 except (JWTError,ValueError,KeyError): raise HTTPException(401,'Invalid or expired token')
 user=db.get(User,uid)
 if not user: raise HTTPException(401,'Account not found')
 return user
@app.get('/health')
def health(): return {'status':'ok','service':'ville-des-gangsters-api'}
@app.post('/auth/register',status_code=201)
def register(b:AuthBody,db:Session=Depends(get_db)):
 name=b.username.lower()
 if db.query(User).filter(User.username==name).first(): raise HTTPException(409,'Username already exists')
 u=User(username=name,password_hash=pwd.hash(b.password));db.add(u);db.flush();db.add(Player(user_id=u.id));db.commit()
 return {'message':'Account created'}
@app.post('/auth/login')
def login(b:AuthBody,db:Session=Depends(get_db)):
 u=db.query(User).filter(User.username==b.username.lower()).first()
 if not u or not pwd.verify(b.password,u.password_hash): raise HTTPException(401,'Invalid username or password')
 return {'access_token':create_token(u.id),'token_type':'bearer','expires_in':int(os.getenv('TOKEN_MINUTES','60'))*60}
@app.get('/me')
def me(u:User=Depends(current_user),db:Session=Depends(get_db)):
 p=db.get(Player,u.id)
 return {'id':u.id,'username':u.username,'display_name':p.display_name,'city_name':p.city_name,'level':p.level,'coins':p.coins,'wood':p.wood,'stone':p.stone,'state':json.loads(p.state_json)}
@app.put('/me/profile')
def profile(b:ProfileBody,u:User=Depends(current_user),db:Session=Depends(get_db)):
 p=db.get(Player,u.id);p.display_name=b.display_name;p.city_name=b.city_name;db.commit();return {'message':'Profile updated'}
@app.put('/me/state')
def save_state(b:StateBody,u:User=Depends(current_user),db:Session=Depends(get_db)):
 # Client state JSON is not trusted as authoritative for balances or progression.
 p=db.get(Player,u.id);p.state_json=json.dumps(b.state,separators=(',',':'));db.commit();return {'message':'State saved'}
@app.post('/friends/request')
def friend_request(b:FriendBody,u:User=Depends(current_user),db:Session=Depends(get_db)):
 target=db.query(User).filter(User.username==b.username.lower()).first()
 if not target: raise HTTPException(404,'Player not found')
 if target.id==u.id: raise HTTPException(400,'Cannot add yourself')
 if db.query(Friendship).filter(Friendship.user_id==u.id,Friendship.friend_id==target.id).first(): raise HTTPException(409,'Request already exists')
 db.add(Friendship(user_id=u.id,friend_id=target.id));db.commit();return {'message':'Friend request sent'}
@app.get('/friends')
def friends(u:User=Depends(current_user),db:Session=Depends(get_db)):
 rows=db.query(Friendship).filter((Friendship.user_id==u.id)|(Friendship.friend_id==u.id)).all()
 return [{'player_id':r.friend_id if r.user_id==u.id else r.user_id,'status':r.status} for r in rows]
@app.post('/alliances')
def create_alliance(b:AllianceBody,u:User=Depends(current_user),db:Session=Depends(get_db)):
 if db.query(Alliance).filter(Alliance.name==b.name).first():raise HTTPException(409,'Alliance name taken')
 a=Alliance(name=b.name,leader_id=u.id);db.add(a);db.flush();db.add(AllianceMember(alliance_id=a.id,user_id=u.id,role='leader'));db.commit();return {'alliance_id':a.id,'name':a.name}
@app.get('/alliances')
def alliances(db:Session=Depends(get_db)):return [{'id':a.id,'name':a.name,'leader_id':a.leader_id} for a in db.query(Alliance).limit(100).all()]
rooms:dict[str,set[WebSocket]]={};lock=asyncio.Lock()
@app.websocket('/ws/chat')
async def chat(ws:WebSocket,token:str,room:str='global'):
 if len(room)>64:await ws.close(code=1008);return
 try:uid=int(jwt.decode(token,JWT_SECRET,algorithms=['HS256'])['sub'])
 except Exception:await ws.close(code=1008);return
 db=SessionLocal();u=db.get(User,uid);db.close()
 if not u:await ws.close(code=1008);return
 await ws.accept()
 async with lock:rooms.setdefault(room,set()).add(ws)
 try:
  while True:
   msg=(await ws.receive_text()).strip()
   if not msg or len(msg)>500:continue
   db=SessionLocal();db.add(ChatMessage(room=room,user_id=uid,username=u.username,message=msg));db.commit();db.close()
   packet=json.dumps({'type':'chat','room':room,'user_id':uid,'username':u.username,'message':msg,'timestamp':datetime.now(timezone.utc).isoformat()})
   async with lock:peers=list(rooms.get(room,set()))
   await asyncio.gather(*(p.send_text(packet) for p in peers),return_exceptions=True)
 except WebSocketDisconnect:pass
 finally:
  async with lock:rooms.get(room,set()).discard(ws)
