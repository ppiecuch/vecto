#include "../windows/font_manager_service.hpp"
#include "../windows/font_manager_platform.hpp"

#include <Security/Security.h>

namespace vecto::ui::windows {
namespace {
// The key lives in the user's login Keychain as a generic password; QSettings never
// contains key material.
enum class KeyOperation { lookup, store, clear };
struct KeyResult { QString key; QString error; };

CFMutableDictionaryRef key_query() {
  CFMutableDictionaryRef query = CFDictionaryCreateMutable(kCFAllocatorDefault, 0,
      &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
  CFDictionarySetValue(query, kSecClass, kSecClassGenericPassword);
  CFDictionarySetValue(query, kSecAttrService, CFSTR("org.vecto.GoogleFonts"));
  CFDictionarySetValue(query, kSecAttrAccount, CFSTR("Vecto"));
  return query;
}

KeyResult access_key(KeyOperation operation, const QString& key = {}) {
  KeyResult result;
  CFMutableDictionaryRef query = key_query();
  if (operation == KeyOperation::lookup) {
    CFDictionarySetValue(query, kSecReturnData, kCFBooleanTrue);
    CFDictionarySetValue(query, kSecMatchLimit, kSecMatchLimitOne);
    CFTypeRef data = nullptr;
    const OSStatus status = SecItemCopyMatching(query, &data);
    if (status == errSecSuccess && data) {
      const auto bytes = static_cast<CFDataRef>(data);
      result.key = QString::fromUtf8(reinterpret_cast<const char*>(CFDataGetBytePtr(bytes)),
                                     static_cast<qsizetype>(CFDataGetLength(bytes)));
    } else if (status != errSecItemNotFound) {
      result.error = QStringLiteral("The Keychain is locked or denied access to the API key.");
    }
    if (data) CFRelease(data);
  } else {
    const OSStatus removed = SecItemDelete(query);
    if (operation == KeyOperation::clear) {
      if (removed != errSecSuccess && removed != errSecItemNotFound)
        result.error = QStringLiteral("The Keychain did not remove the API key.");
    } else {
      QByteArray bytes = key.toUtf8();
      CFDataRef data = CFDataCreate(kCFAllocatorDefault,
          reinterpret_cast<const UInt8*>(bytes.constData()), bytes.size());
      CFDictionarySetValue(query, kSecValueData, data);
      CFDictionarySetValue(query, kSecAttrLabel, CFSTR("Vecto Google Fonts API key"));
      if (SecItemAdd(query, nullptr) != errSecSuccess)
        result.error = QStringLiteral("The Keychain did not store the API key.");
      CFRelease(data);
      volatile char* raw = bytes.data();
      for (qsizetype i = 0; i < bytes.size(); ++i) raw[i] = 0;
    }
  }
  CFRelease(query);
  return result;
}
}

namespace font_manager_internal {
QString stored_google_key(QString* error) {
  auto result = access_key(KeyOperation::lookup);
  if (error) *error = result.error;
  return result.key;
}
}

GoogleKeyStatus FontManagerService::google_key_status() const {
  if (!qEnvironmentVariable("VECTO_GOOGLE_FONTS_API_KEY").isEmpty())
    return {GoogleKeyStatus::Source::environment, QStringLiteral("Managed by VECTO_GOOGLE_FONTS_API_KEY.")};
  const auto result = access_key(KeyOperation::lookup);
  if (!result.error.isEmpty()) return {GoogleKeyStatus::Source::error, result.error};
  if (result.key.isEmpty()) return {GoogleKeyStatus::Source::none,
      QStringLiteral("No Google Fonts API key is configured. Fontsource remains available.")};
  return {GoogleKeyStatus::Source::encrypted_store,
      QStringLiteral("An API key is configured in this user's Keychain.")};
}

bool FontManagerService::set_google_key(const QString& key, QString* error) {
  if (!qEnvironmentVariable("VECTO_GOOGLE_FONTS_API_KEY").isEmpty()) {
    *error = QStringLiteral("The environment-managed key takes precedence."); return false;
  }
  if (key.isEmpty() || key.toUtf8().size() > 512 || key.contains(QChar(0))) {
    *error = QStringLiteral("Enter a valid API key of at most 512 bytes."); return false;
  }
  const auto result = access_key(KeyOperation::store, key);
  if (!result.error.isEmpty()) { *error = result.error; return false; }
  invalidate_catalog(); return true;
}

bool FontManagerService::remove_google_key(QString* error) {
  if (!qEnvironmentVariable("VECTO_GOOGLE_FONTS_API_KEY").isEmpty()) {
    *error = QStringLiteral("The environment-managed key cannot be removed here."); return false;
  }
  const auto result = access_key(KeyOperation::clear);
  if (!result.error.isEmpty()) { *error = result.error; return false; }
  invalidate_catalog(); return true;
}
}  // namespace vecto::ui::windows
