import 'package:flutter_test/flutter_test.dart';
import 'package:smartbus_console/desktop_updates.dart';

void main() {
  test('prompts only for a higher published semantic version', () {
    expect(newerVersion('0.1.3', '0.1.2'), isTrue);
    expect(newerVersion('0.2.0', '0.1.99'), isTrue);
    expect(newerVersion('0.1.2', '0.1.2'), isFalse);
    expect(newerVersion('0.1.1', '0.1.2'), isFalse);
    expect(newerVersion('invalid', '0.1.2'), isFalse);
  });
}
