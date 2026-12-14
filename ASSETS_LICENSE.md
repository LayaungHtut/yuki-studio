# Assets & Third-Party Notices

Yuki Studio separates **source code** from **character artwork and third-party runtime assets**:

## 1. Source Code (`AGPL-3.0-only`)

All source code in `src/` and `backend/` is licensed under the **GNU Affero General Public License v3.0** ([`LICENSE`](./LICENSE)), derived in part from [LangCore Live2D Studio](https://github.com/Misakago/langcore-live2d-studio).

## 2. Default Character Artwork (`CC BY-NC-ND 4.0`)

The bundled default LangCore character assets under `static/model/` (`rig.json` and `parts/*.png`) are copyrighted by **LangCore Tech (语核科技)** and **LangCore Live2D Studio Contributors** and are distributed under [Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International (CC BY-NC-ND 4.0)](https://creativecommons.org/licenses/by-nc-nd/4.0/).

- Permitted: personal learning, non-commercial research, local testing, and sharing with attribution.
- Prohibited without prior written permission: commercial use, paid SaaS offerings, merchandise, or redistributing modified character art.

Original characters you create and load locally retain whatever license you choose.

## 3. Third-Party Runtime Assets

- `static/mediapipe/**` (Google MediaPipe Face Landmarker model & WASM runtime): **Apache License 2.0**.
