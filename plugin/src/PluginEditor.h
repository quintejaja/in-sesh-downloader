// Ventana del plugin, una sola pantalla: temas arriba, cuadro para el link abajo y línea de estado.
// Estilo inspirado en untitled.stream (gris oscuro, esquinas suaves); dibujo propio.
// Hereda de DragAndDropContainer: arrastrar filas fuera de la ventana = arrastrar archivos a FL.
#pragma once

#include "PluginProcessor.h"
#include "Theme.h"
#include "TrackList.h"

#include <juce_audio_processors/juce_audio_processors.h>

namespace dl
{
// Cuadro del link: avisa cuando se pega algo que parece un link (Ctrl+V o menú).
class LinkBox : public juce::TextEditor
{
public:
    std::function<void()> onLinkPasted;
    static bool looksLikeLink (const juce::String& text);
    void insertTextAtCaret (const juce::String& text) override;
};

// Ícono sin fondo; al pasar el mouse aparece un redondel atrás.
class IconButton : public juce::Button
{
public:
    IconButton (const juce::String& name, theme::Icon i, float size, juce::Colour c)
        : juce::Button (name), icon (i), iconSize (size), colour (c) {}
    void paintButton (juce::Graphics&, bool highlighted, bool down) override;

private:
    theme::Icon icon;
    float iconSize;
    juce::Colour colour;
};

class DownloaderEditor : public juce::AudioProcessorEditor,
                         public juce::DragAndDropContainer,
                         private juce::ChangeListener
{
public:
    explicit DownloaderEditor (DownloaderProcessor&);
    ~DownloaderEditor() override;

    void paint (juce::Graphics&) override;
    void resized() override;
    bool keyPressed (const juce::KeyPress&) override;
    void parentHierarchyChanged() override;

private:
    void changeListenerCallback (juce::ChangeBroadcaster*) override;
    bool shouldDropFilesWhenDraggedExternally (const juce::DragAndDropTarget::SourceDetails&,
                                               juce::StringArray& files, bool& canMoveFiles) override;
    void submit();
    void pasteClipboard();
    void chooseFolder();
    bool escape(); // Esc: corta la preescucha o, si no hay, la descarga
    void refreshAll();

    DownloaderProcessor& owner;
    theme::LookAndFeel lookAndFeel;
    LinkBox link;
    IconButton downloadButton { "Bajar", theme::Icon::go, 18.0f, theme::text };
    juce::TextButton pasteButton { "pegar" };
    IconButton folderButton { "Carpeta de descarga", theme::Icon::folder, 24.0f, theme::dimText };
    std::unique_ptr<juce::FileChooser> chooser;
    juce::Label status;
    TrackList tracks;
    juce::Rectangle<int> box; // pastilla del link, la dibuja paint()

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (DownloaderEditor)
};
} // namespace dl
