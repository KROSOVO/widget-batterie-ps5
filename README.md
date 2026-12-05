# 🎮 Widget batterie PS5 (Windows)

Une petite fenêtre flottante qui affiche la batterie de ta manette **DualSense**
ou **DualSense Edge** (PS5), en USB ou en Bluetooth.

Aucune dépendance à installer : ça utilise uniquement Python + tkinter + l'API
Windows (lecture des rapports HID de la manette).

🌐 [**Page du projet**](https://krosovo.github.io/widget-batterie-ps5/) — présentation, aperçu interactif (tu peux y connecter ta manette pour lire son niveau) et support.

💬 [**Discord**](https://discord.com/users/809470888101543977) — support, signalement de bugs et suggestions.

📦 [**Dernière release**](https://github.com/KROSOVO/widget-batterie-ps5/releases/latest) — ZIP prêt à l'emploi (script + lanceur).

## 📸 Aperçu

![Widget batterie PS5](docs/assets/apercu-connecte.svg)

Sur la [page du projet](https://krosovo.github.io/widget-batterie-ps5/), l'aperçu
permet aussi de **connecter une vraie manette** (Chrome ou Edge, via WebHID) et
d'afficher son niveau en direct, sans rien installer.

## ⚙️ Prérequis

- **Windows 10 ou 11**
- **Python 3.8+** avec `tkinter` (inclus dans l'installateur officiel de python.org)
- Une manette **DualSense** ou **DualSense Edge**, appairée en USB ou Bluetooth

## ▶️ Lancer

- **Double-clic** sur `lancer-widget-ps5.bat`
- ou dans un terminal : `py widget_batterie_ps5.py`

## 🖱️ Utiliser

- **Clic gauche + glisser** : déplacer la fenêtre
- **Coin inférieur droit** (zone invisible) : redimensionner
- **Clic droit** : menu (voir plus bas)
- **Icône dans la barre des tâches** (zone de notification) :
  - clic gauche : afficher / masquer la fenêtre
  - clic droit : même menu
- Relancer le script pendant qu'il tourne déjà **ré-affiche la fenêtre**
  (une seule instance à la fois).

## 📋 Menu (clic droit)

| Option | Effet |
|---|---|
| Toujours au premier plan | Passe la fenêtre au-dessus des autres (sinon elle reste derrière) |
| Taille → Petit / Moyen / Grand | Tailles prédéfinies |
| Estimation à 1 % (=) | Lisse l'affichage entre deux paliers ; à décocher pour revenir aux paliers bruts |
| Masquer quand la manette s'éteint | Masque la fenêtre 3 s après extinction de la manette |
| Démarrer avec Windows | Lance le widget automatiquement à l'ouverture de session |
| Aide / Discord | Ouvre le profil Discord (support) |
| Masquer | Masque la fenêtre (ré-ouvrable via l'icône de la barre des tâches) |
| Quitter | Ferme complètement le widget |

## ✨ Comportement

- La fenêtre apparaît **automatiquement quand tu allumes ta manette** et se
  masque quand tu l'éteins (option activable/désactivable).
- Elle est **derrière les autres fenêtres** par défaut (elle ne gêne pas).
- La **position et la taille** sont mémorisées : le widget rouvre à l'endroit
  et à la taille où tu l'as laissé.
- La lecture est **passive** : le widget écoute les rapports HID que la manette
  envoie à Windows et ne modifie aucun réglage (ni vibration, ni LED, ni
  changement de fréquence). À la connexion, il envoie une seule demande de
  lecture (calibration) pour que la manette transmette sa batterie tout de
  suite, sans avoir à lancer un jeu. La consommation reste négligeable.

## 🎨 Ce que ça affiche

| État | Couleur / texte |
|------|-----------------|
| ≥ 50 % | vert |
| 20–49 % | orange |
| < 20 % | rouge |
| En charge | bleu + éclair ⚡ |
| Chargée | vert + « Chargée » |
| Manette éteinte | « Non connectée » |

*La manette ne transmet que **11 paliers** (0 à 10) : un « vrai » 1 % n'est pas
mesurable. Le widget affiche le milieu de la plage (palier `0` → **5 %**,
palier `1` → **15 %**, …) puis **estime** la valeur à 1 % près entre deux
paliers, marquée d'un `=`. L'option « Estimation à 1 % » du menu (clic droit)
permet de revenir aux paliers bruts.*

*Le widget ne joue aucun son et n'affiche aucune notification : seuls les
rapports HID sont lus. Un son entendu à chaque changement de niveau vient donc
d'une autre application.*

## 🛠️ Diagnostic (optionnel)

```powershell
py widget_batterie_ps5.py --once   # lit et affiche la batterie une seule fois
py widget_batterie_ps5.py --list   # liste les périphériques Sony détectés
```

## ❓ Dépannage

- **« Non connectée »** : allume ta manette (touche PS). Si elle est en USB,
  débranche/rebranche-la. Le lien **« Un souci ? Mon Discord »** s'affiche
  alors sous le message : clique dessus pour ouvrir le profil Discord.
- **« Non connectée » alors que la manette est allumée** : appuie sur un bouton
  de la manette (elle doit émettre un rapport). Depuis la v1.1.1, les rapports
  Bluetooth présentés avec l'ID `0x01` (au lieu de `0x31`) sont aussi reconnus.
- **Fenêtre introuvable** : elle est peut-être masquée — clique sur l'icône
  dans la barre des tâches, ou relance le `.bat`.
- **Rien ne s'affiche** : lance `py widget_batterie_ps5.py` dans un terminal
  pour voir l'erreur éventuelle.

*Le niveau est lu directement dans les rapports HID de la manette, selon le
même format que le pilote Linux officiel `hid-playstation`.*

## 📄 Licence

MIT — voir [LICENSE](LICENSE).
