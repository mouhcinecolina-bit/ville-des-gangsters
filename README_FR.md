# Ville des Gangsters — Backend API

FastAPI + PostgreSQL, configuré pour Render Blueprint.

## Endpoints
- GET `/health`
- POST `/auth/register` JSON `{"username":"pseudo","password":"motdepasse-long"}`
- POST `/auth/login` same JSON; returns JWT Bearer token
- GET `/me` with `Authorization: Bearer <token>`
- PUT `/me/profile` JSON `{"display_name":"Nom","city_name":"Ville"}`
- PUT `/me/state` JSON `{"state":{...}}`
- POST `/friends/request` JSON `{"username":"pseudo"}`
- GET `/friends`
- POST `/alliances` JSON `{"name":"Alliance"}`
- GET `/alliances`
- WebSocket `/ws/chat?token=<JWT>&room=global`

## Déploiement Render via Android
1. Dans GitHub, ouvrez le dépôt `ville-des-gangsters`.
2. Ajoutez ces fichiers à la racine du dépôt (Add file > Upload files), puis Commit changes.
3. Render Dashboard > New > Blueprint; connectez le dépôt.
4. Render lit `render.yaml`; confirmez le Web Service et PostgreSQL provisionnés.
5. Attendez le statut Live, puis testez `https://<nom-service>.onrender.com/health`.
6. Godot utilise HTTPS pour REST et WSS pour WebSocket.

## Notes honnêtes
Ce backend réalise un socle: authentification, profil, sauvegarde JSON, demande d'ami non encore acceptée/refusée, création/listing d'alliances et chat WebSocket multi-clients en rooms (sur une instance). Ce n'est pas encore le serveur autoritaire complet du jeu: synchronisation ville/bâtiments/économie avec règles validées serveur, anti-triche complet, workflows d'alliances, rate limits, migrations, modération, tests, et coordination multi-instances restent à implémenter. `/me/state` accepte un JSON client et ne doit pas être utilisé pour les soldes ou progression authoritative. Offre gratuite Render et persistance/limites PostgreSQL changent selon leurs conditions actuelles.
