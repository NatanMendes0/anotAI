#!/bin/bash
set -eu
rev=4979e04f5dcaccb36057e059bbaed8a2f5288315
mkdir -p vendor/whisper.cpp
if [ ! -f vendor/whisper.cpp/CMakeLists.txt ]; then
  curl -fLsS --retry 3 "https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/$rev" -o vendor/whisper.tar.gz
  tar -xzf vendor/whisper.tar.gz --strip-components=1 -C vendor/whisper.cpp
fi
cmake -S vendor/whisper.cpp -B vendor/whisper-build -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_SHARED_LIBS=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF \
  -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DGGML_METAL=OFF -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0
cmake --build vendor/whisper-build --target whisper-cli --parallel 4
python -c "from anotai.settings import Settings; from anotai.transcription import download; download(Settings('vendor'), 'base', lambda *_: None)"
echo '465707469ff3a37a2b9b8d8f89f2f99de7299dac  vendor/models/ggml-base.bin' | shasum -a 1 -c -
