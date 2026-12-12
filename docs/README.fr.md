# go2rtc Monitor — guide français

L'intégration surveille passivement les connexions de go2rtc et regroupe les
sessions par caméra physique. Elle ne modifie aucun flux et n'ouvre aucune vidéo.
Les compteurs représentent des sessions et des pairs réseau, jamais des utilisateurs
Home Assistant authentifiés. La documentation technique complète est dans le
[README anglais](../README.md).

## Installation et premier test

1. Copier `custom_components/go2rtc_monitor` vers
   `/config/custom_components/go2rtc_monitor` sur Home Assistant Core 2026.2 ou ultérieur.
2. Redémarrer HA, puis **Paramètres → Appareils et services → Ajouter une intégration**.
3. Choisir **go2rtc Monitor**, saisir le nom et l'URL de base de Frigate ou go2rtc.
   L'URL complète de l'endpoint de surveillance est également acceptée.
4. Choisir l'authentification, conserver la vérification TLS et valider la connexion.
5. Conserver 5 secondes de rafraîchissement pour commencer et sélectionner les métriques.
6. Dans **Configurer**, vérifier les groupes de flux et les appareils associés.

Pour votre Frigate, sélectionnez le mode Frigate et son endpoint fourni dans le
cahier des charges. Aucune adresse de votre installation n'est codée dans le projet.
Si l'intégration Frigate utilise une autre URL, sélectionner explicitement son
instance dans les options. Les noms de groupes doivent correspondre aux clés de
caméras Frigate pour l'association automatique. Utiliser la sélection manuelle
d'appareil si les correspondances sont ambiguës.

Dans la page des groupes, donner le même nom aux flux d'une caméra physique.
Les noms sont préremplis depuis la configuration Frigate lorsqu'elle est accessible.
Les suffixes de repli, par exemple `_sub`, sont facultatifs et configurables.

## Vérification attendue sur votre installation

- Sans interface de visionnage : 0 session WebRTC et environ 16 connexions internes
  selon votre relevé de référence.
- Ouvrir les vues nécessaires : les compteurs par caméra doivent suivre les
  sessions, avec un total de 4 dans votre scénario de référence.
- Si ces sessions partagent une IP observable : 1 client IP distinct au niveau global.
- Fermer les vues et attendre deux intervalles : les sessions doivent retomber à 0.
- Vérifier que les nouveaux capteurs figurent dans les appareils Frigate existants.
- Recharger l'intégration, vérifier les identifiants d'entités et les associations.
- Couper temporairement l'accès API : l'API doit passer hors ligne et les mesures
  devenir indisponibles, puis récupérer au retour du réseau.

Ces résultats sont couverts par des tests anonymisés ; votre instance réelle n'a
pas été contactée. Une prévisualisation ou un préchargement du navigateur peut
maintenir une connexion. Le NAT, les proxies et les relais limitent le comptage IP.

## Authentification et sécurité

HTTP Basic est disponible pour go2rtc et les proxies compatibles. Pour l'API native
Frigate authentifiée, fournir la valeur d'un cookie `frigate_token` existant ; il
faudra le renouveler à expiration. Aucune connexion automatique par POST n'est faite.
Bearer est disponible pour les déploiements qui l'acceptent. Les redirections HTTP
sont refusées : utiliser l'URL finale. Ne pas exposer le port interne Frigate sur Internet.

Les diagnostics ne contiennent que des compteurs et des informations de fonctionnement.
Les commandes FFmpeg, mots de passe et IP des clients ne sont pas exportés.
Les secrets de configuration restent soumis à la protection des sauvegardes HA.

Le go2rtc géré en interne par HA n'est pas pris en charge. Ne pas activer son API
de débogage pour contourner cette restriction. Les FPS, résolutions, compteurs de
paquets et versions absents de l'endpoint ne sont pas inventés.

## État de publication

Le code est installable manuellement. Le dépôt est
[jul-fls/go2rtc_monitor](https://github.com/jul-fls/go2rtc_monitor) et les métadonnées
du mainteneur sont renseignées. Aucune acceptation HACS / Marketplace n'est annoncée.
Les étapes restantes avant publication sont décrites dans [PUBLISHING.md](PUBLISHING.md).
Le [rapport de validation](VALIDATION.md) distingue les contrôles exécutés des
vérifications qui nécessitent Linux, GitHub ou une instance HA réelle.
