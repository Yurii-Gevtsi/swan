# R8 rules for the release build (isMinifyEnabled = true in build.gradle.kts).
#
# What already keeps itself, so no rules are needed here:
# - JSON models: every class read or written with Moshi has a generated adapter
#   (@JsonClass(generateAdapter = true), ksp codegen); Moshi and the codegen ship the
#   rules that keep those adapters. The app's Moshi has no reflective fallback, and
#   BundledDataCodegenTest fails if a model loses its generated adapter.
# - The map page's JavaScript bridge (MapScreen, addJavascriptInterface): its methods
#   carry @JavascriptInterface, which the default proguard-android-optimize.txt keeps.
# - Room, AdMob, Compose and AndroidX ship their own consumer rules.

# Readable crash reports: keep line numbers, hide the original source file names.
# Play Console de-obfuscates them with the mapping.txt bundled in the uploaded AAB.
-keepattributes SourceFile,LineNumberTable
-renamesourcefileattribute SourceFile
