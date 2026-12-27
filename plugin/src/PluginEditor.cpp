#include "PluginEditor.h"

namespace dl
{
bool LinkBox::looksLikeLink (const juce::String& text)
{
    return text.contains ("://") || text.contains ("spotify:");
}

void LinkBox::insertTextAtCaret (const juce::String& text)
{
    juce::TextEditor::insertTextAtCaret (text);
    if (onLinkPasted && looksLikeLink (text))
        juce::MessageManager::callAsync ([safe = juce::Component::SafePointer<LinkBox> (this)] {
            if (safe != nullptr)
                safe->onLinkPasted();
        });
}

void IconButton::paintButton (juce::Graphics& g, bool highlighted, bool down)
{
    const auto area = getLocalBounds().toFloat();
    if (highlighted || down)
    {
        g.setColour (juce::Colours::white.withAlpha (down ? 0.16f : 0.1f));
        g.fillEllipse (area.reduced (down ? 1.5f : 0.0f));
    }
    theme::drawIcon (g, icon, area, iconSize, colour);
}

DownloaderEditor::DownloaderEditor (DownloaderProcessor& p) : AudioProcessorEditor (p), owner (p), tracks (p)
{
    setLookAndFeel (&lookAndFeel);

    link.setFont (theme::font (17.0f));
    link.setJustification (juce::Justification::centredLeft);
    link.setIndents (0, 0);
    link.setBorder ({});
    for (auto id : { juce::TextEditor::backgroundColourId, juce::TextEditor::outlineColourId,
                     juce::TextEditor::focusedOutlineColourId, juce::TextEditor::shadowColourId })
        link.setColour (id, juce::Colours::transparentBlack);
    link.setTextToShowWhenEmpty ("link (youtube, spotify, soundcloud)...", theme::dimText);
    link.onReturnKey = [this] { submit(); };
    link.onEscapeKey = [this] { escape(); };
    link.onLinkPasted = [this] { submit(); };
    addAndMakeVisible (link);

    downloadButton.onClick = [this] { submit(); };
    addAndMakeVisible (downloadButton);
    pasteButton.onClick = [this] { pasteClipboard(); };
    addAndMakeVisible (pasteButton);
    folderButton.onClick = [this] { chooseFolder(); };
    addAndMakeVisible (folderButton);

    addAndMakeVisible (tracks);
    status.setFont (theme::font (15.0f));
    status.setJustificationType (juce::Justification::centred);
    status.setMinimumHorizontalScale (1.0f);
    addAndMakeVisible (status);

    owner.addChangeListener (this);
    owner.getPreview().addChangeListener (this);
    owner.getCovers().addChangeListener (this);

    setResizable (true, true);
    setResizeLimits (540, 320, 1600, 1200);
    setSize (780, 560);
    setWantsKeyboardFocus (true);
    refreshAll();
}

DownloaderEditor::~DownloaderEditor()
{
    owner.removeChangeListener (this);
    owner.getPreview().removeChangeListener (this);
    owner.getCovers().removeChangeListener (this);
    setLookAndFeel (nullptr);
}

void DownloaderEditor::parentHierarchyChanged()
{
    // La ventana Standalone de JUCE trae un botón "Options" (placa de audio) que acá sobra.
    if (! juce::JUCEApplicationBase::isStandaloneApp())
        return;
    if (auto* window = getTopLevelComponent(); window != nullptr && window != this)
    {
        for (auto* child : window->getChildren())
            if (auto* b = dynamic_cast<juce::TextButton*> (child); b != nullptr && b->getButtonText() == "Options")
                b->setVisible (false);
        if (window->getName() != "@quinte")
            window->setName ("@quinte");
        // Barra de título negra, como el resto.
        if (auto* v4 = dynamic_cast<juce::LookAndFeel_V4*> (&juce::LookAndFeel::getDefaultLookAndFeel()))
            v4->setColourScheme (lookAndFeel.getCurrentColourScheme());
    }
}

void DownloaderEditor::submit()
{
    const auto text = link.getText().trim();
    link.clear();
    if (text.isNotEmpty())
        owner.addLinks (text);
    else
        pasteClipboard(); // cuadro vacío: usa lo copiado
}

void DownloaderEditor::pasteClipboard()
{
    // DOWNLOADER_TEST_LINK: para probar la ventana sin tocar el portapapeles del usuario.
    auto text = juce::SystemStats::getEnvironmentVariable ("DOWNLOADER_TEST_LINK", {});
    if (text.isEmpty())
        text = juce::SystemClipboard::getTextFromClipboard().trim();
    link.clear();
    if (LinkBox::looksLikeLink (text))
        link.insertTextAtCaret (text); // baja solo, igual que con Ctrl+V
    else
        owner.addLinks ({});           // avisa que falta copiar un link
}

void DownloaderEditor::chooseFolder()
{
    // DOWNLOADER_TEST_FOLDER: para probar sin abrir la ventana de Windows.
    const auto test = juce::SystemStats::getEnvironmentVariable ("DOWNLOADER_TEST_FOLDER", {});
    if (test.isNotEmpty())
    {
        owner.setDownloadFolder (juce::File (test));
        return;
    }
    chooser = std::make_unique<juce::FileChooser> (juce::String::fromUTF8 ("¿Dónde guardo las descargas?"),
                                                   owner.getDownloadFolder(), juce::String(), true, false, this);
    chooser->launchAsync (juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectDirectories,
                          [this] (const juce::FileChooser& c) {
                              if (const auto dir = c.getResult(); dir != juce::File()) // vacío = canceló
                                  owner.setDownloadFolder (dir);
                          });
}

void DownloaderEditor::paint (juce::Graphics& g)
{
    g.fillAll (theme::background);

    // Pastilla del link, con una sombra suave.
    juce::Path pill;
    pill.addRoundedRectangle (box.toFloat(), (float) box.getHeight() / 2.0f);
    juce::DropShadow (juce::Colours::black.withAlpha (0.4f), 20, { 0, 5 }).drawForPath (g, pill);
    g.setColour (theme::pill);
    g.fillPath (pill);
}

void DownloaderEditor::resized()
{
    auto area = getLocalBounds().reduced (24, 0);
    folderButton.setBounds (area.getRight() - 44, 16, 44, 44);

    area.removeFromBottom (12);
    status.setBounds (area.removeFromBottom (20));
    area.removeFromBottom (8);
    const int width = juce::jmin (area.getWidth(), 560); // la columna del medio
    box = area.removeFromBottom (54).withSizeKeepingCentre (width, 54);
    auto inner = box.reduced (7, 7);
    downloadButton.setBounds (inner.removeFromRight (40));
    inner.removeFromRight (8);
    pasteButton.setBounds (inner.removeFromRight (90));
    link.setBounds (inner.withTrimmedLeft (15).withTrimmedRight (8));

    // Si la columna llega hasta la carpeta, los temas arrancan más abajo.
    area.removeFromTop (box.getRight() + 8 > folderButton.getX() ? 68 : 24);
    area.removeFromBottom (12);
    tracks.setBounds (area.withSizeKeepingCentre (width, area.getHeight()));
}

void DownloaderEditor::changeListenerCallback (juce::ChangeBroadcaster*)
{
    refreshAll();
}

void DownloaderEditor::refreshAll()
{
    status.setText (owner.getStatusText(), juce::dontSendNotification);
    status.setColour (juce::Label::textColourId, owner.statusIsError() ? theme::error : theme::dimText);
    tracks.refresh();
}

bool DownloaderEditor::keyPressed (const juce::KeyPress& key)
{
    if (key == juce::KeyPress ('v', juce::ModifierKeys::ctrlModifier, 0))
    {
        pasteClipboard();
        return true;
    }
    return key == juce::KeyPress::escapeKey && escape();
}

bool DownloaderEditor::escape()
{
    if (owner.getPreview().isPlaying())
        owner.getPreview().stop();
    else if (owner.isDownloading())
        owner.cancelDownloads();
    else
        return false;
    return true;
}

bool DownloaderEditor::shouldDropFilesWhenDraggedExternally (const juce::DragAndDropTarget::SourceDetails& details,
                                                             juce::StringArray& files, bool& canMoveFiles)
{
    if (auto* paths = details.description.getArray())
        for (auto& p : *paths)
            if (juce::File (p.toString()).existsAsFile())
                files.add (p.toString());
    canMoveFiles = false; // FL copia o referencia el archivo; nunca lo mueve
    return ! files.isEmpty();
}
} // namespace dl
