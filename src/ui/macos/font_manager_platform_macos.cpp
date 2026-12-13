#include "../windows/font_manager_platform.hpp"

#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QProcess>
#include <QtCore/QStandardPaths>
#include <QtCore/QUrl>
#include <QtGui/QDesktopServices>
#include <QtGui/QFontDatabase>
#include <CoreText/CoreText.h>
#include <map>
#include <mutex>

namespace vecto::ui::windows::font_manager_internal {
namespace {
std::mutex font_mutex;
std::map<QString, int> application_fonts;

// Process-scoped CoreText registration: Skia's CoreText font manager sees the font
// in this session, and nothing is written to the user's system font collection.
bool core_text_register(const QString& path, bool add) {
  const QByteArray bytes = QFile::encodeName(path);
  CFURLRef url = CFURLCreateFromFileSystemRepresentation(kCFAllocatorDefault,
      reinterpret_cast<const UInt8*>(bytes.constData()), bytes.size(), false);
  if (!url) return false;
  const bool done = add ? CTFontManagerRegisterFontsForURL(url, kCTFontManagerScopeProcess, nullptr)
                        : CTFontManagerUnregisterFontsForURL(url, kCTFontManagerScopeProcess, nullptr);
  CFRelease(url);
  return done;
}
}

QString user_fonts_directory() {
  return QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) +
      QStringLiteral("/Vecto/Fonts");
}

bool register_user_font(const QString& destination, const QString&, const QString&,
    const QString&, QString* registration, QString* error) {
  std::lock_guard lock(font_mutex);
  const int id = QFontDatabase::addApplicationFont(destination);
  if (id < 0) {
    *error = QStringLiteral("The font system rejected the font; the staged file was rolled back.");
    return false;
  }
  if (!core_text_register(destination, true)) {
    QFontDatabase::removeApplicationFont(id);
    *error = QStringLiteral("Core Text could not register the font for this session.");
    return false;
  }
  application_fonts[destination] = id;
  *registration = QStringLiteral("coretext-process");
  return true;
}

bool remove_user_font(const QString& path, const QString&, QString* error) {
  std::lock_guard lock(font_mutex);
  // Receipts may only remove standalone files in Vecto's per-user font directory.
  const QFileInfo info(path);
  if (info.isSymLink() || info.absolutePath() != QDir(user_fonts_directory()).absolutePath()) {
    *error = QStringLiteral("The font receipt points outside Vecto's current-user font directory.");
    return false;
  }
  const auto found = application_fonts.find(path);
  if (found != application_fonts.end()) core_text_register(path, false);
  if (!QFile::remove(path)) {
    *error = QStringLiteral("The installed font file could not be removed.");
    return false;
  }
  if (found != application_fonts.end()) {
    QFontDatabase::removeApplicationFont(found->second);
    application_fonts.erase(found);
  }
  return true;
}

// Selects the file in Finder; falls back to opening the containing folder.
bool reveal_font_file(const QString& path, QString* error) {
  if (QProcess::execute(QStringLiteral("/usr/bin/open"), {QStringLiteral("-R"), path}) == 0) return true;
  if (QDesktopServices::openUrl(QUrl::fromLocalFile(QFileInfo(path).absolutePath()))) return true;
  *error = QStringLiteral("Finder could not open the selected font's folder.");
  return false;
}

void notify_fonts_changed() {}
}  // namespace vecto::ui::windows::font_manager_internal
