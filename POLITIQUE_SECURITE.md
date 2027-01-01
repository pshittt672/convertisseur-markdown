# Politique de sécurité et de confidentialité — Convertisseur Markdown

Version de la politique : 7 · date : 01/01/2027 · logiciel : Convertisseur Markdown 0.1.0 et suivantes
Éditeur : pshittt672 · licence du logiciel : AGPL-3.0

## 1. Objet et périmètre

Convertisseur Markdown convertit sur votre poste des documents PDF, Word (.docx) et Excel (.xlsx) en fichiers
Markdown (.md), signale les défauts de mise en forme qu'il détecte et vous permet, si vous le choisissez, de faire
relire certains fichiers par Claude Code.

| Donnée | Où elle se trouve | Conservée par le logiciel ? |
|---|---|---|
| Vos documents d'origine | à l'endroit où vous les avez rangés | non : ils sont seulement lus |
| Fichiers .md produits | à côté de chaque document d'origine | non : ils vous appartiennent, en clair, comme les originaux |
| Liste des documents de la session | mémoire du logiciel | non : elle disparaît à la fermeture |
| Réglages (case « Sous-dossiers », dernier dossier ouvert — dont le chemin contient votre nom d'utilisateur Windows —, taille du texte) | `reglages.json`, dossier de l'application dans votre profil Windows | oui |
| Données techniques du moteur d'affichage (WebView2) | dossier `fr.yanntanguy.app.convertisseurmd` de `%LOCALAPPDATA%` | gérées par Windows, sans contenu de vos documents |
| Copies des .md, original préparé et consigne d'une relecture | dossier temporaire de Windows | non : supprimés à la fin de la relecture de chaque document |

## 2. Architecture : tout se passe sur le poste

- La conversion, les corrections de mise en forme, la reconnaissance de caractères des PDF scannés et le
  diagnostic sont faits par un moteur intégré au logiciel (Python et ses bibliothèques, Tesseract). Ils
  fonctionnent sans connexion ; un test automatique vérifie qu'une conversion réussit avec le réseau bloqué.
- Le logiciel n'a aucun serveur, ne collecte aucune statistique et ne vérifie aucune mise à jour en ligne.
- Exceptions, toujours à votre initiative : la relecture par Claude Code (article 6), et le bouton « Comment
  installer Claude Code », qui ouvre la page officielle d'Anthropic dans votre navigateur.

## 3. Chiffrement

Le logiciel ne conserve aucune donnée de document : il n'a donc rien à chiffrer. Les fichiers .md qu'il produit sont
en clair, comme vos documents d'origine ; protégez-les de la même façon (article 4). Un .md peut contenir du HTML venu
du document d'origine : il est inerte dans le logiciel, mais une visionneuse Markdown qui affiche le HTML pourrait
l'interpréter.

## 4. Contrôle d'accès et partage des rôles

La protection de vos documents et des .md produits repose sur votre poste et sur l'endroit où ils sont rangés :

- session Windows protégée par un mot de passe, verrouillage automatique (⊞ Windows + L en quittant le poste) ;
- chiffrement du disque (BitLocker) recommandé ;
- pour un dossier synchronisé (OneDrive, Nextcloud…) : compte protégé par une authentification à deux facteurs
  et aucun lien de partage public vers ce dossier.

Le logiciel ne demande aucun compte et aucun mot de passe.

## 5. Sécurité du logiciel

- La fenêtre du logiciel ne lit ni n'écrit aucun fichier elle-même : chaque action passe par une commande du
  logiciel qui vérifie le chemin (chemin complet, format attendu, fichier existant, raccourcis de type lien
  symbolique refusés).
- Un .md n'est lu pour l'aperçu, ouvert ou envoyé en relecture que s'il fait partie de la liste de la session,
  constituée des fichiers que vous avez ajoutés ; le diagnostic n'est pas soumis à cette liste. Cette vérification
  est une protection complémentaire, pas une barrière absolue.
- Le logiciel lance son moteur intégré (qui lance lui-même Tesseract pour les PDF scannés) et, pour la
  relecture, Claude Code (y compris `claude --version` et `claude auth status`, au démarrage et avant une relecture,
  pour savoir s'il est installé et connecté, et `claude auth login` si vous cliquez sur « Se reconnecter à Claude »),
  toujours avec des arguments fixes et sans passer par un interpréteur de commandes. L'ouverture d'un .md, de l'Explorateur ou
  d'une page web est confiée à Windows.
- Le moteur intégré n'utilise pas le Python éventuellement installé sur le poste. Python et ses bibliothèques sont
  livrés à des versions figées dont les empreintes sont vérifiées lors de la construction ; Tesseract et ses
  bibliothèques sont copiés depuis le poste de construction, sans vérification d'empreinte.
- Un fichier .md existant n'est jamais remplacé sans votre confirmation (« Reconvertir »), et l'écriture est
  atomique : une conversion interrompue ne laisse pas de .md à moitié écrit (voir l'article 7).
- Les documents sont refusés au-delà de 200 Mo ; un fichier Word ou Excel qui se décompresserait en plus de 60 Mo
  (bombe de décompression) ou une feuille Excel de plus de 50 000 lignes sont refusés ; chaque programme lancé est
  limité à 3 Go de mémoire. Les fichiers XML des documents Word sont lus sans entités XML.
- « Arrêter » et la fermeture du logiciel arrêtent aussi les programmes lancés par le moteur, y compris un
  diagnostic en cours.
- L'interface n'utilise aucun stockage du navigateur intégré et applique une politique de sécurité du contenu
  stricte : aucun script ni aucune ressource extérieure ne peut être chargé.

## 6. Relecture par Claude Code (service en ligne)

La relecture est facultative et relève de votre choix et de votre responsabilité.

- Elle n'est possible que si Claude Code est installé sur le poste et connecté à votre compte Claude. Le logiciel
  ne l'installe pas : il vous renvoie vers la page officielle d'Anthropic.
- Si Claude Code est déconnecté, le bouton « Se reconnecter à Claude » ouvre sa propre fenêtre de connexion et votre
  navigateur. Le logiciel ne reçoit ni votre mot de passe ni votre jeton de connexion : il sait seulement si Claude
  Code est connecté. Les identifiants sont gérés par Claude Code.
- À chaque lancement, une confirmation liste les fichiers concernés ; la relecture ne part qu'après avoir coché
  « Je comprends ».
- Le logiciel copie les .md cochés et prépare leur original (texte et, pour un PDF, images de toutes les pages)
  dans un dossier temporaire. Claude Code est lancé dans ce dossier en mode restreint, sans historique conservé :
  selon la documentation de Claude Code, il n'a alors aucun outil capable d'exécuter un programme, ses outils de
  fichiers sont limités à ce dossier, et les réglages et extensions propres à votre installation ne sont pas
  chargés (seuls des réglages imposés par un administrateur s'appliqueraient). Le logiciel ne peut pas le
  vérifier lui-même.
- Ce qui est envoyé à Anthropic par Claude Code, avec votre compte : notamment le contenu de ce dossier temporaire
  (copies des .md cochés, original préparé, consigne de relecture) et des informations techniques propres à Claude
  Code (par exemple le chemin de ce dossier, qui contient votre nom d'utilisateur Windows, et le système utilisé).
- Chaque document est relu par groupes de 10 pages, deux fois : la seconde relecture cherche les erreurs restantes.
- Le logiciel compare ensuite lui-même, sur votre poste et sans intelligence artificielle, les nombres et les mots
  du .md à ceux de l'original, et affiche « Contrôlé » ou « À vérifier » avec les pages concernées. Ce contrôle ne
  garantit pas une relecture parfaite : il ne lit ni les images, ni la disposition des tableaux, et ne détecte pas
  les graphiques dessinés en traits. Vérifiez à l'œil les documents importants.
- Si la relecture d'un document se termine normalement, le .md relu remplace le vôtre (écriture atomique), même s'il
  reste des écarts à vérifier ; un .md que vous avez modifié pendant la relecture n'est jamais écrasé. En cas
  d'erreur ou d'arrêt, rien n'est recopié pour le document en cours ; les documents déjà terminés restent recopiés.
- Les conditions d'utilisation et la politique de confidentialité d'Anthropic s'appliquent aux contenus envoyés.

## 7. Conservation et suppression

- La liste de la session est effacée à la fermeture du logiciel.
- Le dossier temporaire d'une relecture est supprimé à la fin de chaque document. Si le logiciel est fermé pendant
  une relecture, un dossier nommé `convertisseur-markdown-relecture-…` peut rester dans le dossier temporaire de
  Windows : vous pouvez le supprimer.
- Si le logiciel est arrêté brutalement pendant une conversion ou une recopie (par exemple par le gestionnaire des
  tâches), un fichier `….md.convertisseur-tmp` incomplet peut rester à côté du document : il est supprimé à la
  conversion suivante de ce document, ou vous pouvez le supprimer vous-même. Des images de pages
  de l'OCR (`tess_…`) peuvent aussi rester dans le dossier temporaire de Windows : supprimez-les. Le .md lui-même
  n'est jamais laissé à moitié écrit, et un fichier `.tmp` qui vous appartient n'est jamais touché.
- Les versions antérieures à la correction de l'audit du 30/11/2026 laissaient l'historique des relectures dans
  `%USERPROFILE%\.claude\projects\` (dossiers dont le nom contient `convertisseur-markdown-relecture`) : vous pouvez
  supprimer ces dossiers.
- Pour effacer les réglages : supprimez `reglages.json` dans le dossier `fr.yanntanguy.app.convertisseurmd` de
  votre profil (`%APPDATA%`), ou désinstallez le logiciel en cochant la suppression des données.
- Les .md produits vous appartiennent : supprimez-les comme n'importe quel fichier.

## 8. Cadre d'usage et données de tiers

Vous restez responsable des documents que vous convertissez. Si un document contient des données personnelles
d'autres personnes (élèves, patients, clients…), ne le faites pas relire par un service en ligne sans en avoir le
droit ; dans un cadre professionnel, suivez les règles de votre employeur.

## 9. En cas d'incident

- Un .md a été modifié par erreur : reconvertissez le document (« Reconvertir »), ou restaurez une version
  précédente depuis l'historique de votre service de synchronisation.
- Un document sensible a été envoyé en relecture par erreur : consultez les réglages de confidentialité de votre
  compte Claude pour connaître les possibilités de suppression proposées par Anthropic.
- Un poste est perdu ou volé : les .md produits y sont en clair, comme les originaux ; changez les mots de passe
  de la session et des comptes concernés.

## 10. Audit

| Date | Version auditée | Résultat |
|---|---|---|
| 30/11/2026 | 0.1.0 | audit complet (voir AUDIT_SECURITE.md) : aucun constat critique ni élevé ; constats moyens corrigés ; constats faibles corrigés ou documentés |

## 11. Révision

| Version | Date | Modification |
|---|---|---|
| 1 | 30/11/2026 | première version |
| 2 | 30/11/2026 | relecture en mode restreint sur des copies ; précisions sur les fichiers temporaires |
| 3 | 30/11/2026 | corrections de l'audit : limites contre les documents piégés, historique de Claude Code, précisions sur les programmes lancés, les données envoyées et la suppression |
| 4 | 30/11/2026 | fichiers temporaires au nom propre au logiciel, supprimés à la conversion suivante |
| 5 | 30/11/2026 | éditeur désigné par son pseudonyme |
| 6 | 01/01/2027 | bouton de reconnexion à Claude Code et vérification de la connexion |
| 7 | 01/01/2027 | relecture en deux passes avec toutes les pages en images, puis contrôle automatique sur le poste |
