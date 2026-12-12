import 'dart:convert';
import 'dart:typed_data';
import 'package:http/http.dart' as http;
import '../config/api_config.dart';
import '../models/scheme_models.dart';

class ApiService {
  String get _base => ApiConfig.baseUrl.replaceAll(RegExp(r'/$'), '');

  Future<Map<String, dynamic>> getStats() async {
    final res = await http.get(Uri.parse('$_base/stats'));
    if (res.statusCode != 200) {
      throw Exception('Failed to load stats (${res.statusCode})');
    }
    return jsonDecode(res.body);
  }

  Future<AskResponse> askQuestion({
    required String query,
    required String targetLanguage,
    String? classificationFilter,
  }) async {
    final res = await http.post(
      Uri.parse('$_base/ask'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({
        'query': query,
        'target_language': targetLanguage,
        'classification_filter': classificationFilter,
      }),
    );
    if (res.statusCode != 200) {
      throw Exception('Ask failed: ${res.body}');
    }
    return AskResponse.fromJson(jsonDecode(res.body));
  }

  Future<Map<String, List<DiscoveryMatch>>> discoverSchemes(
      Map<String, dynamic> profile) async {
    final res = await http.post(
      Uri.parse('$_base/discover'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(profile),
    );
    if (res.statusCode != 200) {
      throw Exception('Discover failed: ${res.body}');
    }
    final data = jsonDecode(res.body);
    return {
      'central': (data['central_schemes'] as List? ?? [])
          .map((e) => DiscoveryMatch.fromJson(e))
          .toList(),
      'state': (data['state_schemes'] as List? ?? [])
          .map((e) => DiscoveryMatch.fromJson(e))
          .toList(),
    };
  }

  Future<List<SchemeRecord>> listSchemes({
    String? classification,
    String? category,
    String? search,
  }) async {
    final params = <String, String>{};
    if (classification != null && classification != 'All') {
      params['classification'] = classification;
    }
    if (category != null && category.isNotEmpty && category != 'All') {
      params['category'] = category;
    }
    if (search != null && search.isNotEmpty) {
      params['search'] = search;
    }
    final uri = Uri.parse('$_base/schemes').replace(queryParameters: params);
    final res = await http.get(uri);
    if (res.statusCode != 200) {
      throw Exception('List schemes failed: ${res.statusCode}');
    }
    final data = jsonDecode(res.body);
    return (data['schemes'] as List? ?? [])
        .map((e) => SchemeRecord.fromJson(e))
        .toList();
  }

  Future<SchemeRecord> getSchemeDetail(String schemeId) async {
    final res = await http.get(Uri.parse('$_base/schemes/$schemeId'));
    if (res.statusCode != 200) {
      throw Exception('Scheme detail failed: ${res.statusCode}');
    }
    return SchemeRecord.fromJson(jsonDecode(res.body));
  }

  Future<Map<String, dynamic>> reindex() async {
    final res = await http.post(Uri.parse('$_base/admin/reindex'));
    if (res.statusCode != 200) {
      throw Exception('Reindex failed: ${res.body}');
    }
    return jsonDecode(res.body);
  }

  Future<List<dynamic>> getLogs() async {
    final res = await http.get(Uri.parse('$_base/admin/logs'));
    if (res.statusCode != 200) return [];
    return jsonDecode(res.body)['logs'] ?? [];
  }

  Future<Map<String, dynamic>> uploadPdf({
    required Uint8List bytes,
    required String filename,
    required String schemeName,
    required String classification,
    String? stateName,
  }) async {
    final req =
        http.MultipartRequest('POST', Uri.parse('$_base/admin/upload-pdf'));
    req.fields['scheme_name'] = schemeName;
    req.fields['classification'] = classification;
    if (stateName != null && stateName.isNotEmpty) {
      req.fields['state_name'] = stateName;
    }
    req.files.add(http.MultipartFile.fromBytes('file', bytes, filename: filename));
    final streamed = await req.send();
    final body = await streamed.stream.bytesToString();
    if (streamed.statusCode != 200) {
      throw Exception('Upload failed: $body');
    }
    return jsonDecode(body);
  }
}
