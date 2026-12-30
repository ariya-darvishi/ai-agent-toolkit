import Foundation

public struct BillingClient {
    public func fetchUserProfile(id: String) -> String {
        return "user-profile:\(id)"
    }
}
