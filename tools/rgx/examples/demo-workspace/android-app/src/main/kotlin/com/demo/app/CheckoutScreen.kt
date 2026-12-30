package com.demo.app

import com.demo.billing.BillingService

class CheckoutScreen(private val service: BillingService) {
    fun render(id: String): String = service.loadUserProfile(id)
}
