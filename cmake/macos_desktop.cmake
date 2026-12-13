# The macOS desktop: Vecto.app on Apple silicon. Qt is linked statically (Qt 6.12+),
# the canvas presents through Vulkan into a CAMetalLayer using the KosmicKrisp driver
# bundled in Contents/Frameworks, and OCIO/OIIO/FFmpeg dylibs sit beside it.
find_package(Qt6 ${VECTO_QT_VERSION_REQUIREMENT} REQUIRED COMPONENTS Network Svg)
enable_language(OBJCXX)

include("${CMAKE_CURRENT_LIST_DIR}/vulkan_presenter.cmake")

include("${CMAKE_CURRENT_LIST_DIR}/desktop_window_sources.cmake")
# Regenerate the icon with tools/make_macos_icon.py when the brand icon changes.
set(_vecto_macos_icon "${CMAKE_CURRENT_SOURCE_DIR}/packaging/macos/Vecto.icns")
set_source_files_properties("${_vecto_macos_icon}" PROPERTIES MACOSX_PACKAGE_LOCATION Resources)
add_executable(Vecto MACOSX_BUNDLE
  "${_vecto_macos_icon}"
  ${VECTO_DESKTOP_WINDOW_SOURCES}
  src/ui/windows/font_manager_window.cpp
  src/ui/windows/font_manager_dialogs.cpp
  src/ui/windows/font_manager_service.cpp
  src/ui/macos/font_manager_settings_macos.cpp
  src/ui/macos/font_manager_platform_macos.cpp
  src/renderer/macos/metal_layer.mm)
# Objective-C++ shares no precompiled header with the C++ sources.
set_source_files_properties(src/renderer/macos/metal_layer.mm PROPERTIES SKIP_PRECOMPILE_HEADERS ON)
target_link_libraries(Vecto PRIVATE vecto_product_presenter vecto_skia_renderer)
target_include_directories(Vecto PRIVATE include src "${VECTO_SKIA_ROOT}")
target_compile_features(Vecto PRIVATE cxx_std_20)
target_compile_definitions(Vecto PRIVATE ${VECTO_SKIA_PLATFORM_DEFINITIONS} VECTO_PRODUCT_SCENE)
target_link_libraries(Vecto PRIVATE vecto::color vecto::application vecto::qt_boundary
  vecto_skia_binary Qt6::Core Qt6::Gui Qt6::Widgets Qt6::Network Qt6::Svg
  Vulkan::Vulkan ${VECTO_AUDITED_SKIA_SYSTEM_LIBRARIES}
  "-framework AppKit" "-framework QuartzCore" "-framework Metal" "-framework Security")
# Static Qt: platform, image, icon and TLS plugins link into the executable.
qt_import_plugins(Vecto
  INCLUDE Qt6::QCocoaIntegrationPlugin Qt6::QSvgPlugin Qt6::QSvgIconPlugin
    Qt6::QJpegPlugin Qt6::QGifPlugin Qt6::QICNSPlugin Qt6::QSecureTransportBackendPlugin)
qt_add_resources(Vecto vecto_brand
  PREFIX "/vecto" BASE "${CMAKE_CURRENT_SOURCE_DIR}/assets/app"
  FILES assets/app/brand/vecto-icon.png)
if(TARGET vecto_image_io)
  target_link_libraries(Vecto PRIVATE vecto::image_io)
  target_compile_definitions(Vecto PRIVATE VECTO_LINKED_IMAGES)
endif()

set_target_properties(Vecto PROPERTIES
  OUTPUT_NAME Vecto
  MACOSX_BUNDLE_INFO_PLIST "${CMAKE_CURRENT_SOURCE_DIR}/packaging/macos/Info.plist.in"
  MACOSX_BUNDLE_GUI_IDENTIFIER org.vecto.Vecto
  MACOSX_BUNDLE_BUNDLE_NAME Vecto
  MACOSX_BUNDLE_ICON_FILE Vecto.icns
  MACOSX_BUNDLE_BUNDLE_VERSION "${PROJECT_VERSION}"
  MACOSX_BUNDLE_SHORT_VERSION_STRING "${PROJECT_VERSION}"
  # Bundled dylibs (Vulkan loader and driver, OCIO, OIIO, FFmpeg) live in Frameworks.
  BUILD_RPATH "@executable_path/../Frameworks;${VECTO_OCIO_ROOT}/lib;${VECTO_OIIO_ROOT}/lib;${VECTO_VULKAN_ROOT}/lib"
  INSTALL_RPATH "@executable_path/../Frameworks")

# Vulkan runtime inside the bundle: the loader finds KosmicKrisp through the ICD manifest
# in Contents/Resources/vulkan/icd.d (the loader searches the bundle's Resources folder).
add_custom_command(TARGET Vecto POST_BUILD
  COMMAND "${CMAKE_COMMAND}" -E make_directory "$<TARGET_BUNDLE_CONTENT_DIR:Vecto>/Frameworks"
  COMMAND "${CMAKE_COMMAND}" -E make_directory "$<TARGET_BUNDLE_CONTENT_DIR:Vecto>/Resources/vulkan/icd.d"
  COMMAND "${CMAKE_COMMAND}" -E copy_if_different
    "${VECTO_VULKAN_ROOT}/lib/libvulkan.1.dylib"
    "${VECTO_VULKAN_ROOT}/lib/libvulkan_kosmickrisp.dylib"
    "$<TARGET_BUNDLE_CONTENT_DIR:Vecto>/Frameworks/"
  COMMAND "${CMAKE_COMMAND}" -E copy_if_different
    "${CMAKE_CURRENT_SOURCE_DIR}/packaging/macos/kosmickrisp_icd.json"
    "$<TARGET_BUNDLE_CONTENT_DIR:Vecto>/Resources/vulkan/icd.d/"
  VERBATIM)
