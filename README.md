# 🧭 Agent v bludišti – A\* a BIDI

Desktopová aplikace, ve které agent hledá **nejlevnější cestu bludištěm** načteným z obrázku.
Agent má kromě polohy i **směr natočení** (sever, východ, jih, západ), takže se počítá nejen s kroky, ale i s otáčením.

Semestrální práce z předmětu **NNUI1**.

---

## ✨ Funkce

- **Dva algoritmy:** A\* s přípustnou heuristikou a obousměrné hledání (BIDI), které zohledňuje cenu cesty
- **Rozpoznání bludiště z obrázku:** `.png`, `.jpg` i `.bmp`, včetně barevných stěn, okolních obrázků a drobného šumu
- **Animace hledání:** nastavitelná rychlost kroku (10–1000 ms), pozastavení a pokračování
- **Výsledky:** cena cesty, počet akcí, prohledané a vygenerované stavy, efektivní faktor větvení b\*, čas výpočtu
- **Ovládání myší:** levé tlačítko nastaví start, pravé cíl; souřadnice lze zadat i ručně

## 🎮 Akce agenta

| Akce | Značka | Cena |
|---|:---:|:---:|
| Otočení o 90° doleva | `L` | 2 |
| Otočení o 90° doprava | `R` | 2 |
| Otočení o 180° | `U` | 3 |
| Krok vpřed o jedno pole | `F` | 5 |

Agent smí vstoupit jen na pole s cestou a nemůže opustit bludiště.

## 🎨 Barvy v aplikaci

| Barva | Význam |
|---|---|
| 🟥 červená | start a výsledná cesta |
| 🟦 modrá | prohledaný prostor (A\*, BIDI od startu) |
| 🟪 fialová | prohledaný prostor (BIDI od cíle) |
| 🟩 zelená | cíl |

## 🚀 Spuštění

Je potřeba **Python 3.10+**.

```bash
pip install -r requirements.txt
python main.py
```

Při spuštění z IDE (např. PyCharm) se prohledávané stavy vypisují do konzole ve tvaru

```
[A*] expanduji (x=3, y=5, V)  g=17  h=40  f=57
```

Ve spustitelném `.exe` se výpis vypíná.

### Vlastní bludiště

Stačí přidat obrázek do složky `mazes/` nebo vedle programu. Objeví se v nabídce **Bludiště** po dalším spuštění.

## 📦 Sestavení .exe

```bash
pip install pyinstaller
python -m PyInstaller --onefile --windowed --name Bludiste main.py
```

Výsledný `dist/Bludiste.exe` běží na Windows bez instalace Pythonu. Obrázky bludišť dejte do stejné složky jako `.exe`.

## 🗂️ Struktura projektu

```
├── main.py               okno aplikace, kreslení a ovládání
├── search.py             stavový prostor agenta, A*, BIDI, heuristika, faktor větvení
├── maze_recognition.py   rozpoznání cest a stěn z obrázku
└── mazes/                ukázková bludiště
```

## 🔍 Jak funguje rozpoznání bludiště

1. Barva cesty je nejčastější světlá barva v obrázku.
2. Pixel patří k cestě, pokud se od této barvy liší méně, než je tolerance. Tu program určí sám Otsuovou metodou.
3. Za bludiště se považuje největší souvislý útvar ze stěn, okolní obrázky a popisky se ignorují.
4. Z naměřené šířky cest a stěn se sestaví mřížka polí.
5. Pole je průchozí, když je jeho střed převážně cesta. Tím se potlačí drobné nepřesnosti v obrázku.
