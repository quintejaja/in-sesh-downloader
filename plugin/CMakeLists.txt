# in-sesh-downloader — plugin VST3 + app Standalone para FL Studio (Windows).
# Compilar: ver ../docs/SETUP.md
cmake_minimum_required(VERSION 3.25)

project(Downloader VERSION 0.1.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")  # sin DLLs del runtime

include(FetchContent)
set(FETCHCONTENT_QUIET OFF)
FetchContent_Declare(
    JUCE
    GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
    GIT_TAG 8.0.18-security  # fijado: cambiarlo a mano, probando todo de nuevo
    GIT_SHALLOW TRUE
)
FetchContent_MakeAvailable(JUCE)

# JUCE arma el .ico al configurar: si cambia el dibujo, hay que volver a configurar.
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/../assets/downloader.png")

juce_add_plugin(Downloader
    PRODUCT_NAME "in-sesh-downloader"
    COMPANY_NAME "in-sesh-downloader"
    BUNDLE_ID "local.downloader.plugin"
    PLUGIN_MANUFACTURER_CODE Dnlr
    PLUGIN_CODE Dnld
    FORMATS VST3 Standalone
    # Instrumento (generador): en FL se agrega al Channel Rack y la preescucha sale por su
    # pista del Mixer. No usa MIDI ni procesa audio de entrada.
    IS_SYNTH TRUE
    NEEDS_MIDI_INPUT FALSE
    NEEDS_MIDI_OUTPUT FALSE
    IS_MIDI_EFFECT FALSE
    EDITOR_WANTS_KEYBOARD_FOCUS TRUE
    VST3_CATEGORIES Instrument Tools
    ICON_BIG "${CMAKE_CURRENT_SOURCE_DIR}/../assets/downloader.png"
    COPY_PLUGIN_AFTER_BUILD FALSE  # lo copia scripts/install-dev.ps1 (necesita admin)
)

# Y que el ícono nuevo entre de verdad en el .exe y el .vst3 (JUCE no declara esta dependencia).
set(juce_code "${CMAKE_CURRENT_BINARY_DIR}/Downloader_artefacts/JuceLibraryCode")
set_source_files_properties("${juce_code}/Downloader_resources.rc" PROPERTIES OBJECT_DEPENDS "${juce_code}/icon.ico")

target_sources(Downloader PRIVATE
    src/PluginProcessor.cpp
    src/PluginEditor.cpp
    src/EngineClient.cpp
    src/Protocol.cpp
    src/TrackList.cpp
    src/Preview.cpp
    src/CoverCache.cpp
    src/Theme.cpp
)

# Carpeta del motor cuando se compila desde el repo (en una instalación se usa
# %LOCALAPPDATA%\in-sesh-downloader\engine; ver EngineClient::findEngineDir).
file(TO_NATIVE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/../engine" DEV_ENGINE_DIR)
string(REPLACE "\\" "\\\\" DEV_ENGINE_DIR_ESCAPED "${DEV_ENGINE_DIR}")

target_compile_definitions(Downloader PUBLIC
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_VST3_CAN_REPLACE_VST2=0
    JUCE_DISPLAY_SPLASH_SCREEN=0
    JUCE_APPLICATION_NAME_STRING="$<TARGET_PROPERTY:Downloader,JUCE_PRODUCT_NAME>"
    JUCE_APPLICATION_VERSION_STRING="$<TARGET_PROPERTY:Downloader,JUCE_VERSION>"
)

# El instalador se compila con OFF: así el plugin que se reparte no lleva la ruta de esta PC.
option(DOWNLOADER_DEV_ENGINE "Usar el motor de ../engine si no hay uno instalado" ON)
if(DOWNLOADER_DEV_ENGINE)
    target_compile_definitions(Downloader PRIVATE DOWNLOADER_DEV_ENGINE_DIR="${DEV_ENGINE_DIR_ESCAPED}")
endif()

# Los fuentes están en UTF-8 (textos con acentos).
target_compile_options(Downloader PRIVATE $<$<CXX_COMPILER_ID:MSVC>:/utf-8>)

target_link_libraries(Downloader
    PRIVATE
        juce::juce_audio_utils
    PUBLIC
        juce::juce_recommended_config_flags
        juce::juce_recommended_lto_flags
        juce::juce_recommended_warning_flags
)
