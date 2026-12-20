#!/bin/sh
# Build a private copy of the two MMDAgent-EX targets needed by demo.py.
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
git clone --depth 1 --branch v2.1 https://github.com/mmdagent-ex/MMDAgent-EX.git "$dest"
cd "$dest"
if [ "$(git rev-parse HEAD)" != "860216d99d87ec4603ad0382366381112ee0cbd9" ]; then
    echo "Unexpected source revision. Stopping before build." >&2
    exit 1
fi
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
cmake -S . -B build -DCMAKE_CXX_STANDARD=17 -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.10
cmake --build build --parallel 3 --target MMDAgent-EX Plugin_Remote
printf 'Use --host "%s/Release"\n' "$PWD"
