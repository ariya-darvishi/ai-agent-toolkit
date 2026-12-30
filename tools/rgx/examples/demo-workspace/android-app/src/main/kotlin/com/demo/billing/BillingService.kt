package com.demo.billing

class BillingService {
    // Legacy userProfile helper comment
    fun loadUserProfile(userProfileId: String): String {
        val user_profile = "user-profile:$userProfileId"
        return user_profile
    }
}
