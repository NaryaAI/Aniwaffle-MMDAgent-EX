#!/bin/sh
# Build a private copy of MMDAgent-EX and the four plugins used by waffle-tts.
set -eu
case "$(uname -s)" in
    Darwin) ;;
    *) echo "Run this script on macOS." >&2; exit 1 ;;
esac
dest=${1:-"$HOME/MMDAgent-EX-2.1"}
if [ -e "$dest" ] || [ -L "$dest" ]; then
    echo "Choose a new directory. Already exists: $dest" >&2
    exit 1
fi
mkdir "$dest"
cd "$dest"
curl -fL --retry 3 --connect-timeout 20 -o source.tar.gz \
    https://codeload.github.com/mmdagent-ex/MMDAgent-EX/tar.gz/refs/tags/v2.1
echo "d0bb88c96061bdae12f950e36a1b38b56be1a43d46093942aef0a5771aeb70ce  source.tar.gz" | shasum -a 256 -c -
tar -xzf source.tar.gz --strip-components 1
# In v2.1, the Cocoa enable-full-screen function uses win without declaring it.
# Use the same window as the adjacent disable-full-screen function.
git apply <<'PATCH'
diff --git a/Library_GLFW/src/lib/cocoa/cocoa_window.m b/Library_GLFW/src/lib/cocoa/cocoa_window.m
--- a/Library_GLFW/src/lib/cocoa/cocoa_window.m
+++ b/Library_GLFW/src/lib/cocoa/cocoa_window.m
@@ -1075,4 +1075,5 @@
 void _glfwPlatformEnableFullScreen()
 {
+    NSWindow* win = (NSWindow*)_glfwWin.window;
 #ifdef NSWindowStyleMaskFullScreen
     if (([win styleMask] & NSWindowStyleMaskFullScreen) == 0) {
PATCH
# Homebrew Poco headers require C++17. v2.1 forces C++14 for this target.
sed -i '' 's/-std=c++14/-std=c++17/' Library_MMDAgent/CMakeLists.txt
# The bundled libpng uses zlib directly. Link it explicitly on Apple Silicon.
cat >> Library_libpng/CMakeLists.txt <<'CMAKE'

find_package(ZLIB REQUIRED)
target_link_libraries(LIBPNG PUBLIC ZLIB::ZLIB)
CMAKE
# Recent SDKs no longer ship the legacy AGL framework.
if [ ! -d "$(xcrun --show-sdk-path)/System/Library/Frameworks/AGL.framework" ]; then
    sed -i '' '/"-framework AGL"/d' CMakeLists.txt
fi
cmake -S . -B build -DCMAKE_CXX_STANDARD=17 -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.10
cmake --build build --parallel 3 --target MMDAgent-EX Plugin_AnyScript Plugin_VIManager Plugin_Remote Plugin_Audio
printf 'Built "%s/Release/MMDAgent-EX"\n' "$PWD"
