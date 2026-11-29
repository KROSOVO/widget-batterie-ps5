# 🎮 Widget batterie PS5 (Windows)

Une petite fenêtre flottante qui affiche la batterie de ta manette **DualSense**
ou **DualSense Edge** (PS5), en USB ou en Bluetooth.

Aucune dépendance à installer : ça utilise uniquement Python + tkinter + l'API
Windows (lecture des rapports HID de la manette).

🌐 [**Page du projet**](https://krosovo.github.io/widget-batterie-ps5/) — présentation, aperçu et support.

💬 [**Discord**](https://discord.com/users/809470888101543977) — support, signalement de bugs et suggestions.

📦 [**Dernière release**](https://github.com/KROSOVO/widget-batterie-ps5/releases/latest) — ZIP prêt à l'emploi (script + lanceur).

## 📸 Aperçu

![Widget batterie PS5](docs/assets/apercu-connecte.svg)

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
| Masquer quand la manette s'éteint | Masque la fenêtre 3 s après extinction de la manette |
| Démarrer avec Windows | Lance le widget automatiquement à l'ouverture de session |
| Aide / Discord | Ouvre le profil Discord (support) |
| Masquer | Masque la fenêtre (ré-ouvrable via l'icône de la barre des tâches) |
| Quitter | Ferme complètement le widget |

## ✨ Comportement

- La fenêtre apparaît **automatiquement quand tu allumes ta manette** et se
  masque quand tu l'éteins (option activable/désactivable).
- Elle est **derrière les autres fenêtres** par défaut (elle ne gêne pas).
- La position est mémorisée entre deux lancements.
- La lecture est **passive** : le widget écoute les rapports HID que la manette
  envoie déjà à Windows, sans jamais lui envoyer de commande (ni vibration, ni
  LED, ni changement de fréquence). La consommation supplémentaire est donc
  négligeable.

## 🎨 Ce que ça affiche

| État | Couleur / texte |
|------|-----------------|
| ≥ 50 % | vert |
| 20–49 % | orange |
| < 20 % | rouge |
| En charge | bleu + éclair ⚡ |
| Chargée | vert + « Chargée » |
| Manette éteinte | « Non connectée » |

*La batterie est affichée au milieu de sa plage réelle : le niveau `0`
(= 0–9 %) s'affiche donc **5 %**, le niveau `10` (= 100 %) s'affiche 100 %.*

## 🛠️ Diagnostic (optionnel)

```powershell
py widget_batterie_ps5.py --once   # lit et affiche la batterie une seule fois
py widget_batterie_ps5.py --list   # liste les périphériques Sony détectés
```

## ❓ Dépannage

- **« Non connectée »** : allume ta manette (touche PS). Si elle est en USB,
  débranche/rebranche-la. Le lien **« Un souci ? Mon Discord »** s'affiche
  alors sous le message : clique dessus pour ouvrir le profil Discord.
- **Fenêtre introuvable** : elle est peut-être masquée — clique sur l'icône
  dans la barre des tâches, ou relance le `.bat`.
- **Rien ne s'affiche** : lance `py widget_batterie_ps5.py` dans un terminal
  pour voir l'erreur éventuelle.

*Le niveau est lu directement dans les rapports HID de la manette, selon le
même format que le pilote Linux officiel `hid-playstation`.*

## 📄 Licence

MIT — voir [LICENSE](LICENSE).
