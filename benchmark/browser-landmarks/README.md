# SB-57 browser landmark benchmark

A small standalone page that measures how many camera frames per second MediaPipe Holistic landmark processing completes in a browser on this device. It is separate from the `frontend/` app and adds no dependency to it.

Method, configuration, privacy notes, run instructions and results are in [docs/benchmark/SB-57_Browser_Landmark_Benchmark.md](../../docs/benchmark/SB-57_Browser_Landmark_Benchmark.md).

```sh
npm ci
npm run fetch-model
npm run dev      # http://127.0.0.1:5174
npm test
```

Camera frames are processed locally and are not drawn, saved or sent. The model file and the copied WASM runtime are git-ignored.
