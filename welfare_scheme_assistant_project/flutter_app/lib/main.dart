import 'package:flutter/material.dart';
import 'screens/admin_screen.dart';
import 'screens/ask_screen.dart';
import 'screens/discover_screen.dart';
import 'screens/explorer_screen.dart';
import 'screens/home_screen.dart';

void main() {
  runApp(const WelfareSchemeApp());
}

class WelfareSchemeApp extends StatelessWidget {
  const WelfareSchemeApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Welfare Scheme Assistant',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorSchemeSeed: const Color(0xFF0D47A1),
      ),
      home: const MainShell(),
    );
  }
}

class MainShell extends StatefulWidget {
  const MainShell({super.key});

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int _index = 0;
  String _language = 'en';
  String _explorerFilter = 'All';

  @override
  Widget build(BuildContext context) {
    final pages = [
      HomeScreen(
        language: _language,
        onLanguageChanged: (l) => setState(() => _language = l),
        onGoToAsk: () => setState(() => _index = 1),
        onGoToDiscover: () => setState(() => _index = 2),
        onExploreFiltered: (f) => setState(() {
          _explorerFilter = f;
          _index = 3;
        }),
      ),
      AskScreen(
        language: _language,
        onLanguageChanged: (l) => setState(() => _language = l),
      ),
      const DiscoverScreen(),
      ExplorerScreen(
        key: ValueKey(_explorerFilter),
        initialClassification: _explorerFilter,
      ),
      const AdminScreen(),
    ];

    return Scaffold(
      appBar: AppBar(
        title: const Text('Bilingual Welfare Scheme Assistant'),
      ),
      body: pages[_index],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.home), label: 'Home'),
          NavigationDestination(icon: Icon(Icons.question_answer), label: 'Ask'),
          NavigationDestination(icon: Icon(Icons.explore), label: 'Discover'),
          NavigationDestination(icon: Icon(Icons.list_alt), label: 'Schemes'),
          NavigationDestination(icon: Icon(Icons.admin_panel_settings), label: 'Admin'),
        ],
      ),
    );
  }
}
