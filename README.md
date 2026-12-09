# NNUI1 – 1. semestrální práce: agent v bludišti (A* a BIDI)

## Spuštění ze zdrojových kódů (PyCharm)
```
pip install -r requirements.txt
python main.py
```
Prohledávané stavy (x, y, směr, g, h, f) se vypisují do okna **Run** v PyCharmu. V `.exe` se nevypisují.

## Soubory
| soubor | co dělá |
|---|---|
| `main.py` | okno aplikace, kreslení, tlačítka |
| `search.py` | agent, A*, BIDI, heuristika, efektivní faktor větvení |
| `maze_recognition.py` | rozpoznání bludiště z obrázku (cesta / stěna) |

## Sestavení .exe (Windows, nic dalšího se neinstaluje)
Obrázky bludišť (`.png`, `.jpg`, `.bmp`) stačí dát vedle `Bludiste.exe`.
```
pip install pyinstaller
python -m PyInstaller --onefile --windowed --name Bludiste main.py
```
