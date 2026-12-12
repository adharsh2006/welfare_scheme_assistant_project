class ApiConfig {
  /// Override at build/run time with:
  /// flutter run --dart-define=API_BASE_URL=https://your-cloud-api.onrender.com
  static String baseUrl = const String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://localhost:8000',
  );
}
