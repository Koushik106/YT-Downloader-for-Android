import 'package:flet/flet.dart';
import 'package:flutter/services.dart';

class ShareReceiverService extends FletService {
  ShareReceiverService({required super.control});

  static const MethodChannel _channel = MethodChannel("flet_share_link");

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(_invokeMethod);
  }

  Future<dynamic> _invokeMethod(String name, dynamic args) async {
    switch (name) {
      case "take":
        return _channel.invokeMethod<String>("take");
      default:
        throw Exception("Unknown ShareReceiver method: $name");
    }
  }

  @override
  void dispose() {
    control.removeInvokeMethodListener(_invokeMethod);
    super.dispose();
  }
}
