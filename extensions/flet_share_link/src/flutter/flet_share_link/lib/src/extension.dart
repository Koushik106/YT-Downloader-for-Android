import 'package:flet/flet.dart';

import 'share_receiver.dart';

class Extension extends FletExtension {
  @override
  FletService? createService(Control control) {
    switch (control.type) {
      case "ShareReceiver":
        return ShareReceiverService(control: control);
      default:
        return null;
    }
  }
}
