# Împodobire brad

Joc în browser în care împodobești bradul cu mâinile tale, prin camera web. Bradul e în stânga, raftul cu nouă cutii în dreapta: globuri roșii, aurii și albastre, picături de sticlă, țurțuri, fundițe, beteală, luminițe și steaua din vârf.

## Cum se joacă
1. Pune mâna pe o cutie. Podoaba se lipește singură de mănușă.
2. Du-o la brad și ține mâna pe loc o clipă. Rămâne acolo.
3. Ține mâna pe „E gata!”: se sting luminile, se aprind beculețele, ninge și cântă „O, brad frumos”. Poți salva o poză cu bradul.

Merge cu ambele mâini odată. Dacă stai aproape de cameră, poți și să strângi pumnul ca să iei o podoabă și să-l deschizi ca să o pui. Se poate juca și fără cameră, cu mouse-ul sau cu degetul.

Camera merge doar pe o adresă `https://` (de exemplu GitHub Pages) sau pe `localhost`. Imaginea e prelucrată în browser și nu se trimite nicăieri.

## Cum e făcut
- `urmarire.js`: MediaPipe Pose (corpul, distanța, mâinile de departe) și Hand Landmarker (palma și pumnul, de aproape). Zona de joc se potrivește singură după umerii jucătorului.
- `joc.js`: jocul și compunerea imaginilor cu Three.js. Podoabele trec pe după ace cu ajutorul hărții de adâncime a bradului.
- `blender/scena.py`: toată scena, modelată prin cod și randată cu Blender Cycles.

Refacerea imaginilor:

```bash
pip install bpy numpy pillow
python blender/scena.py randari
python blender/impacheteaza.py randari assets
```

Pornire locală: `python3 -m http.server`, apoi `http://localhost:8000`.
