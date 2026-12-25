package com.alphalens.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun ConsentScreen(onAccept: () -> Unit) {
    var checked by remember { mutableStateOf(false) }
    Surface(color = MaterialTheme.colorScheme.background, modifier = Modifier.fillMaxSize()) {
        Column(modifier = Modifier.fillMaxSize().padding(20.dp)) {
            Text("欢迎使用 AlphaLens", fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
            Text("请先阅读并确认以下内容", fontSize = 12.sp, color = Color(0xFF8493AD), modifier = Modifier.padding(top = 4.dp))
            Column(
                modifier = Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(top = 14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF111B2D)), shape = RoundedCornerShape(16.dp)) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text("风险揭示", fontSize = 14.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(6.dp))
                        Text(
                            "AlphaLens 是量化研究与数据展示工具，不是荐股软件，不构成证券投资咨询或交易指令。模型输出的是概率、排序与区间，不是确定性结果，也不是收益承诺。历史回测、实时 IC、论文与基准结果均不能保证未来表现。\n\nA 股存在 T+1、涨跌停、停牌、流动性、退市、做空受限、政策变化等风险；模型可能失效、漂移、过拟合，数据可能延迟或错误。请根据自身财务状况、投资目标与风险承受能力独立决策。",
                            fontSize = 11.sp,
                            lineHeight = 18.sp,
                            color = Color(0xFFC5D3E8),
                        )
                    }
                }
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF111B2D)), shape = RoundedCornerShape(16.dp)) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text("隐私与数据", fontSize = 14.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(6.dp))
                        Text(
                            "我们仅收集提供服务所必需的信息：应用内随机设备 ID、App 版本、推送 token、自选/提醒与脱敏使用日志。不收集通讯录、相册、精确位置、短信或通话记录。\n\n行情/预测请求会发送至服务端；推送可能经 FCM 或国内厂商通道发送。你可以在设置中管理通知、注销账号或申请导出/删除数据。完整条款见项目 compliance/ 目录中的《风险揭示书》与《隐私政策》。",
                            fontSize = 11.sp,
                            lineHeight = 18.sp,
                            color = Color(0xFFC5D3E8),
                        )
                    }
                }
                Text(
                    "本原型当前使用 MOCK_DEMO 示例数据；正式版本需替换为授权数据源，并完成法务/合规评审。",
                    fontSize = 10.sp,
                    color = Color(0xFF8493AD),
                    lineHeight = 16.sp,
                )
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp).testTag("consent_row").clickable { checked = !checked },
            ) {
                Checkbox(checked = checked, onCheckedChange = { checked = it })
                Text("我已阅读并同意《风险揭示书》与《隐私政策》", fontSize = 11.sp, color = Color(0xFFD5E1F5))
            }
            Button(
                onClick = onAccept,
                enabled = checked,
                modifier = Modifier.fillMaxWidth().testTag("consent_accept"),
            ) { Text("同意并进入", fontWeight = FontWeight.Bold) }
            Text(
                "不同意将无法使用本工具。",
                fontSize = 10.sp,
                color = Color(0xFF66758F),
                modifier = Modifier.padding(top = 8.dp).align(Alignment.CenterHorizontally),
            )
        }
    }
}
