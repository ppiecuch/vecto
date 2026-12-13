// macOS desktop snapshot: QScreen::grabWindow(0) reads every display through
// ScreenCaptureKit, once the user grants Vecto the Screen Recording permission.
// Without it macOS returns only the desktop picture and Vecto's own windows, which
// still serves sampling inside Vecto.
#include "../linux/desktop_snapshot.hpp"

#include <QtGui/QGuiApplication>
#include <QtGui/QScreen>
#include <QtGui/QPixmap>

#include <algorithm>

namespace vecto::ui::windows {

bool DesktopSnapshot::root_readable() { return true; }

bool DesktopSnapshot::capture(const QWidget*) {
  areas_.clear();
  for (auto* screen : QGuiApplication::screens()) {
    auto image = screen->grabWindow(0).toImage();
    if (image.isNull()) { areas_.clear(); return false; }
    areas_.push_back({screen->geometry(), std::move(image)});
  }
  return !areas_.empty();
}

std::optional<QColor> DesktopSnapshot::pixel(QPoint logical) const {
  for (auto area = areas_.rbegin(); area != areas_.rend(); ++area) {
    if (!area->bounds.contains(logical)) continue;
    const double sx = double(area->image.width()) / area->bounds.width();
    const double sy = double(area->image.height()) / area->bounds.height();
    const int x = std::clamp(qRound((logical.x() - area->bounds.x()) * sx), 0, area->image.width() - 1);
    const int y = std::clamp(qRound((logical.y() - area->bounds.y()) * sy), 0, area->image.height() - 1);
    return area->image.pixelColor(x, y);
  }
  return std::nullopt;
}

}  // namespace vecto::ui::windows
