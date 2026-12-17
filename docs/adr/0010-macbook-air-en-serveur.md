# 0010 — Le MacBook Air M1 en serveur : FileVault, services système, accès et déploiement

- Statut : accepté
- Date : 2026-12-17

## Contexte

- L'Air (macOS 27) est dédié à Jarvis, branché, allumé la plupart du temps mais parfois éteint.
- Il contient des pièces d'identité, des papiers d'impôts, etc. : s'il est volé, ils ne doivent pas être lisibles.
- Avec FileVault, macOS interdit l'ouverture de session automatique. Depuis macOS 26, sur puce Apple, un Mac chiffré peut être déverrouillé à distance en SSH après un redémarrage (le Wi-Fi fonctionne depuis macOS 26.5).
- Les programmes lancés à l'ouverture d'une session (`LaunchAgents`, app Ollama de la barre des menus) ne démarrent pas sans session ouverte.

## Décision

**Chiffrement et démarrage**
- **FileVault activé.** Après un redémarrage, déverrouillage en SSH depuis le Mac perso (ou une app SSH sur l'iPhone), ou au clavier de l'Air.
- **Ollama, le serveur web et l'indexeur sont des services système** (`LaunchDaemons` avec la clé `UserName`, qui tournent sous le compte de l'utilisateur), relancés automatiquement en cas de plantage (`KeepAlive`).
- Le dossier des documents (`~/JarvisDocs`) est en dehors de Documents, Bureau et Téléchargements, que macOS protège contre la lecture par des programmes en arrière-plan.

**Veille, batterie, mises à jour**
- Couvercle ouvert, écran éteint au bout d'une minute, option « Empêcher la suspension automatique sur adaptateur secteur lorsque l'écran est éteint » cochée.
- Charge limitée à **80 %** (Réglages > Batterie > (i) à côté de Recharge ; macOS 26.4 ou plus).
- Mises à jour de macOS téléchargées automatiquement mais **installées à la main**. Pour un redémarrage prévu, `fdesetup authrestart` évite le déverrouillage manuel une fois.

**Accès**
- **Un mot de passe unique**, enregistré sous forme hachée ; session de 30 jours sur le téléphone.
- **HTTP sur le réseau local**, à l'adresse `http://jarvis.local:8000` (l'Air est renommé « jarvis ») ; pare-feu de macOS activé.
- En développement, le serveur n'écoute que la machine elle-même (`127.0.0.1`).
- SSH activé, accessible seulement depuis le réseau local, avec un mot de passe solide.
- **Tailscale plus tard** (accès depuis l'extérieur et HTTPS, sans changer le code), après avoir appris sans.

**Déploiement**
- `scripts/deploy.sh`, lancé depuis le Mac perso : envoi du code sur GitHub, puis, en SSH sur l'Air, `git pull`, `uv sync`, redémarrage des services et vérification que Jarvis répond.
- Chaque machine a son `config.toml` local, jamais commité ; le dépôt contient `config.example.toml`.

## Conséquences

- Après une panne ou une mise à jour, Jarvis reste indisponible jusqu'au déverrouillage. Les coupures de courant sont couvertes par la batterie.
- Si l'Air est volé, les documents restent illisibles.

## Options écartées

- **FileVault désactivé + ouverture de session automatique** : redémarrage autonome, mais un voleur lit tout.
- **Couvercle fermé avec `pmset disablesleep`** : non documenté par Apple, réputé peu fiable sur puce Apple, et l'Air (sans ventilateur) refroidit moins bien.
- **HTTPS local avec certificats** : alertes sur l'iPhone, gestion des certificats ; le Wi-Fi chiffre déjà les échanges.
- **Mise à jour automatique sur l'Air** ou **runner GitHub Actions sur l'Air** : un commit cassé ferait tomber le serveur, et un dépôt public qui exécute du code sur la machine est un risque de sécurité.
