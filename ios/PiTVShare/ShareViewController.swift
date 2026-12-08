import UIKit

/// Body arrives with E11 (Share to TV). The extension target exists now so the project layout is final.
final class ShareViewController: UIViewController {
    override func viewDidLoad() {
        super.viewDidLoad()
        extensionContext?.completeRequest(returningItems: nil)
    }
}
