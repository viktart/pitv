import Observation

/// Cross-cutting UI state that any layout (and the shortcuts) can drive: right now, whether Settings is open.
@MainActor
@Observable
final class UIRouter {
    var showSettings = false
}
