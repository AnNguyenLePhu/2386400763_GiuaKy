import 'api_client.dart';
import 'session.dart';

/// Doi tuong dung chung toan app (don gian, khong can thu vien quan ly state).
final session = Session();
final api = ApiClient(session);
