package com.alphalens.app

import android.Manifest
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.rule.GrantPermissionRule
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ConsentFlowTest {
    @get:Rule(order = 0)
    val permissionRule: GrantPermissionRule = GrantPermissionRule.grant(Manifest.permission.POST_NOTIFICATIONS)

    @get:Rule(order = 1)
    val composeRule = createAndroidComposeRule<MainActivity>()

    @Test
    fun consentScreenAcceptsAndShowsHome() {
        composeRule.onNodeWithText("欢迎使用 AlphaLens").assertIsDisplayed()
        composeRule.onNodeWithTag("consent_accept").assertIsNotEnabled()
        composeRule.onNodeWithTag("consent_row").performClick()
        composeRule.onNodeWithTag("consent_accept").assertIsEnabled().performClick()
        composeRule.waitForIdle()
        composeRule.onNodeWithText("今日 Top 信号").assertIsDisplayed()
    }
}
