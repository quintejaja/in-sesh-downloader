#include "Theme.h"

namespace dl::theme
{
juce::Colour forService (Service s)
{
    switch (s)
    {
        case Service::spotify:    return spotify;
        case Service::youtube:    return youtube;
        case Service::soundcloud: return soundcloud;
        case Service::unknown:    break;
    }
    return dimText;
}

juce::Font font (float height, bool bold)
{
    return juce::Font (juce::FontOptions ("Arial", height, bold ? juce::Font::bold : juce::Font::plain))
        .withExtraKerningFactor (-0.02f);
}

juce::Path squircle (juce::Rectangle<float> area, float radius)
{
    const float r = juce::jmin (radius, area.getWidth() / 2.0f, area.getHeight() / 2.0f);
    const auto inner = area.reduced (r);
    const juce::Point<float> corners[] { inner.getBottomRight(), inner.getBottomLeft(), inner.getTopLeft(), inner.getTopRight() };
    juce::Path p;
    constexpr int steps = 12;
    for (int c = 0; c < 4; ++c)
        for (int i = 0; i <= steps; ++i)
        {
            const float a = juce::MathConstants<float>::halfPi * ((float) c + (float) i / (float) steps);
            const auto curve = [r] (float v) { return std::copysign (std::sqrt (std::abs (v)), v) * r; };
            const auto point = corners[c].translated (curve (std::cos (a)), curve (std::sin (a)));
            if (c == 0 && i == 0)
                p.startNewSubPath (point);
            else
                p.lineTo (point);
        }
    p.closeSubPath();
    return p;
}

void drawIcon (juce::Graphics& g, Icon icon, juce::Rectangle<float> area, float size, juce::Colour colour)
{
    // Dibujados en una grilla de 256 x 256, en el orden de `Icon`.
    static const juce::Path paths[] {
        juce::Drawable::parseSVGPath (
              "M232,88V200.89A15.13,15.13,0,0,1,216.89,216H40a16,16,0,0,1-16-16V64A16,16,0,0,1,40,48H93.33a16.12,16"
              ".12,0,0,1,9.6,3.2L130.67,72H216A16,16,0,0,1,232,88Z"),
        juce::Drawable::parseSVGPath (
              "M240,128a15.74,15.74,0,0,1-7.6,13.51L88.32,229.65a16,16,0,0,1-16.2.3A15.86,15.86,0,0,1,64,216.13V39."
              "87a15.86,15.86,0,0,1,8.12-13.82,16,16,0,0,1,16.2.3L232.4,114.49A15.74,15.74,0,0,1,240,128Z"),
        juce::Drawable::parseSVGPath (
              "M216,48V208a16,16,0,0,1-16,16H160a16,16,0,0,1-16-16V48a16,16,0,0,1,16-16h40A16,16,0,0,1,216,48ZM96,3"
              "2H56A16,16,0,0,0,40,48V208a16,16,0,0,0,16,16H96a16,16,0,0,0,16-16V48A16,16,0,0,0,96,32Z"),
        juce::Drawable::parseSVGPath (
              "M244,56v48a12,12,0,0,1-12,12H184a12,12,0,1,1,0-24H201.1l-19-17.38c-.13-.12-.26-.24-.38-.37A76,76,0,1"
              ",0,127,204h1a75.53,75.53,0,0,0,52.15-20.72,12,12,0,0,1,16.49,17.45A99.45,99.45,0,0,1,128,228h-1.37A1"
              "00,100,0,1,1,198.51,57.06L220,76.72V56a12,12,0,0,1,24,0Z"),
        juce::Drawable::parseSVGPath (
              "M144.49,136.49l-80,80a12,12,0,0,1-17-17L119,128,47.51,56.49a12,12,0,0,1,17-17l80,80A12,12,0,0,1,144."
              "49,136.49Zm80-17-80-80a12,12,0,1,0-17,17L199,128l-71.52,71.51a12,12,0,0,0,17,17l80-80A12,12,0,0,0,22"
              "4.49,119.51Z")
    };
    const auto box = area.withSizeKeepingCentre (size, size);
    g.setColour (colour);
    g.fillPath (paths[(int) icon], juce::AffineTransform::scale (size / 256.0f).translated (box.getX(), box.getY()));
}

// Botón con texto ("pegar"): pastilla blanca.
void LookAndFeel::drawButtonBackground (juce::Graphics& g, juce::Button& b, const juce::Colour&, bool highlighted, bool down)
{
    auto area = b.getLocalBounds().toFloat();
    if (down)
        area = area.reduced (2.0f);
    g.setColour (juce::Colour (highlighted || down ? 0xffd2d2d2 : 0xffffffff));
    g.fillRoundedRectangle (area, area.getHeight() / 2.0f);
}

LookAndFeel::LookAndFeel()
{
    auto scheme = juce::LookAndFeel_V4::getDarkColourScheme();
    scheme.setUIColour (ColourScheme::windowBackground, background);
    scheme.setUIColour (ColourScheme::widgetBackground, background);
    scheme.setUIColour (ColourScheme::menuBackground, panel);
    scheme.setUIColour (ColourScheme::outline, juce::Colour (0xff3a3a3a));
    scheme.setUIColour (ColourScheme::defaultText, text);
    scheme.setUIColour (ColourScheme::defaultFill, spotify);
    scheme.setUIColour (ColourScheme::highlightedText, juce::Colours::white);
    scheme.setUIColour (ColourScheme::highlightedFill, spotify.darker (0.3f));
    scheme.setUIColour (ColourScheme::menuText, text);
    setColourScheme (scheme);

    setColour (juce::TextButton::textColourOffId, background);
    setColour (juce::ListBox::backgroundColourId, background);
    setColour (juce::CaretComponent::caretColourId, text);
}
} // namespace dl::theme
