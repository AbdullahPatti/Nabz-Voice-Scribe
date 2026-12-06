#!/usr/bin/env bash
# Cross-builds whisper-cli and llama-server for Android with the NDK and puts them in app/src/main/jniLibs/<abi>/
# as lib*.so (Android only unpacks lib*.so files to an executable folder). Same engine versions as the PC runs:
# whisper.cpp from ../whisper.cpp/src, llama.cpp b11912 (commit 961c376) cloned into native-build/.
#
#   bash android/build_native.sh            # both ABIs: arm64-v8a (the phone) and x86_64 (the PC emulator)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SDK=${ANDROID_SDK:-/d/android/sdk}
NDK=$(ls -d "$SDK"/ndk/* | sort -V | tail -1)
CMAKE_DIR=$(ls -d "$SDK"/cmake/* | sort -V | tail -1)
CMAKE="$CMAKE_DIR/bin/cmake"; NINJA="$CMAKE_DIR/bin/ninja"
WSRC="$HERE/../whisper.cpp/src"
LSRC="$HERE/native-build/llama.cpp"
[ -d "$LSRC" ] || git clone -q --depth 1 --branch b11912 https://github.com/ggml-org/llama.cpp "$LSRC"

for ABI in ${ABIS:-arm64-v8a x86_64}; do
  ARCH=()
  # Pixel 8 Pro (Tensor G3: Cortex-X3/A715/A510) has dotprod, fp16 and i8mm; the Termux build detected the same.
  [ "$ABI" = arm64-v8a ] && ARCH=(-DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod+fp16+i8mm)
  COMMON=(-G Ninja -DCMAKE_MAKE_PROGRAM="$NINJA" -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
          -DANDROID_ABI="$ABI" -DANDROID_PLATFORM=android-26 -DANDROID_STL=c++_static -DCMAKE_BUILD_TYPE=Release
          -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF "${ARCH[@]}")
  OUT="$HERE/app/src/main/jniLibs/$ABI"; mkdir -p "$OUT"

  B="$HERE/native-build/whisper-$ABI"
  "$CMAKE" -S "$WSRC" -B "$B" "${COMMON[@]}" -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF -DWHISPER_SDL2=OFF >/dev/null
  "$CMAKE" --build "$B" --target whisper-cli -j 8
  cp "$B/bin/whisper-cli" "$OUT/libwhisper_cli.so"

  B="$HERE/native-build/llama-$ABI"
  "$CMAKE" -S "$LSRC" -B "$B" "${COMMON[@]}" -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF \
      -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF >/dev/null
  "$CMAKE" --build "$B" --target llama-server -j 8
  cp "$B/bin/llama-server" "$OUT/libllama_server.so"
  "$NDK"/toolchains/llvm/prebuilt/*/bin/llvm-strip "$OUT"/*.so
done
ls -la "$HERE"/app/src/main/jniLibs/*
