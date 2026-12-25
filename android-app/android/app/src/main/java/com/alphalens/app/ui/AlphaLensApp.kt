package com.alphalens.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.alphalens.app.data.AlphaLensApi
import com.alphalens.app.data.AlertEngine
import com.alphalens.app.data.ConsentStore
import com.alphalens.app.data.FactorContribution
import com.alphalens.app.data.IndexQuote
import com.alphalens.app.data.LocalCache
import com.alphalens.app.data.MarketOverview
import com.alphalens.app.data.MarketSocket
import com.alphalens.app.data.ModelCenter
import com.alphalens.app.data.ModelVote
import com.alphalens.app.data.Prediction
import com.alphalens.app.data.RankingItem
import com.alphalens.app.data.RankingResponse
import com.alphalens.app.data.RiskFlag
import com.alphalens.app.data.ServerConfig
import com.alphalens.app.data.StockSnapshot
import com.alphalens.app.data.WatchlistItem
import kotlinx.coroutines.launch
import kotlinx.coroutines.Dispatchers

private val UpRed = Color(0xFFFF5C5C)
private val DownGreen = Color(0xFF1FD1A5)
private val Muted = Color(0xFF8493AD)
private val CardBg = Color(0xFF111B2D)
private val Blue = Color(0xFF5B9DFF)
private val Purple = Color(0xFFA78BFA)
private val Amber = Color(0xFFFFB020)

private data class TabItem(val id: String, val label: String, val icon: androidx.compose.ui.graphics.vector.ImageVector)

private val TABS = listOf(
    TabItem("home", "首页", Icons.Default.Home),
    TabItem("rank", "榜单", Icons.Default.List),
    TabItem("watch", "自选", Icons.Default.Star),
    TabItem("model", "模型", Icons.Default.Build),
    TabItem("profile", "我的", Icons.Default.Person),
)

@Composable
fun AlphaLensApp() {
    val context = LocalContext.current
    var consentAccepted by remember { mutableStateOf(ConsentStore.hasConsent(context)) }
    if (!consentAccepted) {
        ConsentScreen(onAccept = {
            ConsentStore.accept(context)
            consentAccepted = true
        })
        return
    }
    var tab by rememberSaveable { mutableStateOf("home") }
    var detailCode by rememberSaveable { mutableStateOf<String?>(null) }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = {
            if (detailCode == null) {
                NavigationBar(containerColor = Color(0xFF0A111E)) {
                    TABS.forEach { item ->
                        NavigationBarItem(
                            selected = tab == item.id,
                            onClick = { tab = item.id },
                            icon = { Icon(item.icon, contentDescription = item.label) },
                            label = { Text(item.label, fontSize = 10.sp) },
                        )
                    }
                }
            }
        },
    ) { padding ->
        Box(modifier = Modifier.padding(padding).fillMaxSize()) {
            val code = detailCode
            if (code != null) {
                DetailScreen(code = code, onBack = { detailCode = null })
            } else {
                when (tab) {
                    "home" -> HomeScreen(onOpen = { detailCode = it }, onModel = { tab = "model" })
                    "rank" -> RankScreen(onOpen = { detailCode = it })
                    "watch" -> WatchScreen(onOpen = { detailCode = it })
                    "model" -> ModelScreen()
                    else -> ProfileScreen(onServerSaved = { tab = "home" })
                }
            }
        }
    }
}

@Composable
private fun HomeScreen(onOpen: (String) -> Unit, onModel: () -> Unit) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    var overview by remember { mutableStateOf<MarketOverview?>(null) }
    var rankings by remember { mutableStateOf<RankingResponse?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var liveState by remember { mutableStateOf("connecting") }
    var stale by remember { mutableStateOf(true) }
    val stream = remember {
        MarketSocket(
            onTick = { tick ->
                overview = tick.market
                val next = RankingResponse(
                    horizon = "1d",
                    items = tick.top,
                    total = tick.top.size,
                    asOf = tick.asOf,
                    modelVersion = rankings?.modelVersion ?: "ensemble_20261225",
                    stale = false,
                )
                rankings = next
                scope.launch(Dispatchers.IO) {
                    LocalCache.saveOverview(context, tick.market)
                    LocalCache.saveRankings(context, next)
                }
                stale = false
                liveState = "connected"
                error = null
                AlertEngine.evaluate(context, tick)
            },
            onState = { state ->
                liveState = state
                if (state == "connected") {
                    stale = false
                    error = null
                }
            },
        )
    }
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> stream.start()
                Lifecycle.Event.ON_STOP -> stream.stop()
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        if (lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) {
            stream.start()
        }
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            stream.stop()
        }
    }
    LaunchedEffect(Unit) {
        try {
            val alertList = AlphaLensApi.getAlerts()
            AlertEngine.setAlerts(alertList)
        } catch (_: Exception) {
            // 提醒加载失败不阻塞行情/预测展示
        }
        try {
            val cachedOverview = LocalCache.loadOverview(context)
            val cachedRankings = LocalCache.loadRankings(context)
            if (cachedOverview != null) overview = cachedOverview
            if (cachedRankings != null) rankings = cachedRankings
        } catch (_: Exception) {
            // 缓存损坏/版本迁移失败时忽略，继续走网络
        }
        try {
            val ov = AlphaLensApi.getOverview()
            val rk = AlphaLensApi.getRankings(limit = 5)
            overview = ov
            rankings = rk
            LocalCache.saveOverview(context, ov)
            LocalCache.saveRankings(context, rk)
            stale = false
            error = null
        } catch (e: Exception) {
            if (overview == null) error = e.message ?: "无法连接后端"
        }
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Column {
                Text("AlphaLens", fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
                Text("多模型 A 股实时研究终端 · ${liveLabel(liveState)}${if (stale) " · 缓存/可能延迟" else ""}", fontSize = 11.sp, color = Muted)
            }
        }
        if (error != null) item { ErrorCard(error!!) }
        overview?.let { ov ->
            item { IndexRow(ov.indices) }
            item { ModelStrip(ov, onModel) }
        }
        item { SectionTitle("今日 Top 信号", "综合分数 · 多模型 rank 集成 · 示例数据") }
        rankings?.items?.let { rows ->
            items(rows, key = { it.code }) { item -> RankingCard(item) { onOpen(item.code) } }
        }
        if (overview == null && error == null) item { LoadingCard("正在加载市场概览…") }
        item { Disclaimer() }
    }
}

@Composable
private fun IndexRow(indices: List<IndexQuote>) {
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(indices, key = { it.code }) { idx ->
            Card(
                colors = CardDefaults.cardColors(containerColor = CardBg),
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier.width(116.dp),
            ) {
                Column(modifier = Modifier.padding(10.dp)) {
                    Text(idx.name, fontSize = 10.sp, color = Muted, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(fmt(idx.price), fontSize = 15.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 4.dp))
                    Text(fmtPct(idx.pctChg), fontSize = 11.sp, color = pctColor(idx.pctChg), modifier = Modifier.padding(top = 2.dp))
                }
            }
        }
    }
}

@Composable
private fun ModelStrip(ov: MarketOverview, onModel: () -> Unit) {
    Card(
        colors = CardDefaults.cardColors(containerColor = Color(0xFF14243F)),
        shape = RoundedCornerShape(18.dp),
        modifier = Modifier.fillMaxWidth().clickable { onModel() },
    ) {
        Row(modifier = Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(
                modifier = Modifier.size(38.dp).clip(RoundedCornerShape(11.dp)).background(Color(0xFF233B63)),
                contentAlignment = Alignment.Center,
            ) { Text("◈", fontSize = 18.sp, color = Color(0xFFB9D4FF)) }
            Spacer(Modifier.width(11.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text("${ov.modelSummary.activeModels} 个 Active 模型 · 平均置信 ${ov.modelSummary.avgConfidence.toInt()}", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                Text("${ov.regime.label} / ${ov.regime.volatility}波动 · ${ov.modelSummary.lastUpdate.take(19).replace("T", " ")}", fontSize = 10.sp, color = Color(0xFFB5C7E6), modifier = Modifier.padding(top = 3.dp))
                Text("行情：${statusLabel(ov.marketStatus)} · 数据源：${ov.source}", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 2.dp))
            }
            Text("›", fontSize = 20.sp, color = Color(0xFFB8CCF0))
        }
    }
}

@Composable
private fun SectionTitle(title: String, sub: String) {
    Column(modifier = Modifier.padding(top = 4.dp)) {
        Text(title, fontSize = 15.sp, fontWeight = FontWeight.Bold)
        Text(sub, fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 2.dp))
    }
}

@Composable
private fun RankingCard(item: RankingItem, onClick: () -> Unit) {
    Card(
        colors = CardDefaults.cardColors(containerColor = CardBg),
        shape = RoundedCornerShape(18.dp),
        modifier = Modifier.fillMaxWidth().clickable { onClick() },
    ) {
        Column(modifier = Modifier.padding(13.dp)) {
            Row(verticalAlignment = Alignment.Top) {
                Box(
                    modifier = Modifier.size(24.dp).clip(RoundedCornerShape(7.dp)).background(if (item.rank <= 3) Color(0xFF3A3020) else Color(0xFF1D3150)),
                    contentAlignment = Alignment.Center,
                ) { Text("${item.rank}", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = if (item.rank <= 3) Amber else Color(0xFF9FC4FF)) }
                Spacer(Modifier.width(8.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(item.name, fontSize = 14.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text("${item.code} · ${item.board}", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 2.dp))
                }
                Column(horizontalAlignment = Alignment.End) {
                    Text(fmt(item.price), fontSize = 15.sp, fontWeight = FontWeight.Bold)
                    Text(fmtPct(item.pctChg), fontSize = 11.sp, color = pctColor(item.pctChg), modifier = Modifier.padding(top = 2.dp))
                }
            }
            if (item.sparkline.isNotEmpty()) {
                Sparkline(item.sparkline, Modifier.fillMaxWidth().height(34.dp).padding(top = 6.dp), pctColor(item.pctChg))
            }
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                Text("${item.score.toInt()} 分", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = Color(0xFFCFE2FF))
                Spacer(Modifier.width(8.dp))
                ScoreBar(item.score / 100.0, Modifier.weight(1f))
                Spacer(Modifier.width(8.dp))
                Text("${confLabel(item.confidence)}置信 · ${item.confidence.toInt()}", fontSize = 10.sp, color = Muted)
            }
            Row(modifier = Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Tag("预期 ${signedPct(item.expectedReturn * 100)}", Color(0xFFB9D4FF), Color(0xFF1A2E4D))
                item.riskFlags.take(2).forEach { flag -> Tag(flag, Amber, Color(0xFF2D2618)) }
            }
        }
    }
}

@Composable
private fun ScoreBar(fraction: Double, modifier: Modifier = Modifier) {
    Box(modifier = modifier.height(6.dp).clip(RoundedCornerShape(99.dp)).background(Color(0xFF223047))) {
        Box(modifier = Modifier.fillMaxWidth(fraction.coerceIn(0.0, 1.0).toFloat()).height(6.dp).clip(RoundedCornerShape(99.dp)).background(Blue))
    }
}

@Composable
private fun Sparkline(points: List<Float>, modifier: Modifier = Modifier, color: Color = Blue) {
    Canvas(modifier = modifier) {
        if (points.size < 2) return@Canvas
        val lo = points.minOrNull() ?: 0f
        val hi = points.maxOrNull() ?: 1f
        val span = (hi - lo).takeIf { it > 0.0001f } ?: 1f
        val path = Path()
        points.forEachIndexed { i, v ->
            val x = size.width * i / (points.size - 1)
            val y = size.height * (1f - (v - lo) / span)
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path = path, color = color, style = Stroke(width = 2.dp.toPx()))
    }
}

@Composable
private fun RankScreen(onOpen: (String) -> Unit) {
    var horizon by remember { mutableStateOf("1d") }
    var ranking by remember { mutableStateOf<RankingResponse?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(horizon) {
        error = null
        try {
            ranking = AlphaLensApi.getRankings(horizon = horizon, limit = 50)
        } catch (e: Exception) {
            error = e.message ?: "加载失败"
        }
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Column {
                Text("榜单", fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
                Text("全 A 横截面预测 · ${horizonLabel(horizon)}周期 · 示例数据", fontSize = 11.sp, color = Muted)
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("1d" to "次日", "5d" to "5日", "20d" to "20日").forEach { (id, label) ->
                    Pill(label, selected = horizon == id) { horizon = id }
                }
            }
        }
        if (error != null) item { ErrorCard(error!!) }
        ranking?.items?.let { rows ->
            items(rows, key = { it.code }) { item -> RankingCard(item) { onOpen(item.code) } }
        }
        if (ranking == null && error == null) item { LoadingCard("正在加载榜单…") }
        item { Disclaimer() }
    }
}

@Composable
private fun DetailScreen(code: String, onBack: () -> Unit) {
    var snapshot by remember { mutableStateOf<StockSnapshot?>(null) }
    var prediction by remember { mutableStateOf<Prediction?>(null) }
    var bars by remember { mutableStateOf<List<Float>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(code) {
        try {
            snapshot = AlphaLensApi.getSnapshot(code)
            prediction = AlphaLensApi.getPrediction(code, "1d")
            bars = AlphaLensApi.getBars(code, "1m", 60).map { it.close.toFloat() }
        } catch (e: Exception) {
            error = e.message ?: "加载失败"
        }
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Card(
                    colors = CardDefaults.cardColors(containerColor = CardBg),
                    shape = RoundedCornerShape(11.dp),
                    modifier = Modifier.clickable { onBack() },
                ) { Text("‹", fontSize = 24.sp, modifier = Modifier.padding(horizontal = 12.dp, vertical = 2.dp)) }
                Spacer(Modifier.width(10.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(snapshot?.name ?: code, fontSize = 18.sp, fontWeight = FontWeight.ExtraBold)
                    Text("$code · ${snapshot?.board ?: "—"} · 示例数据", fontSize = 10.sp, color = Muted)
                }
                Column(horizontalAlignment = Alignment.End) {
                    Text(fmt(snapshot?.price ?: 0.0), fontSize = 21.sp, fontWeight = FontWeight.ExtraBold, color = pctColor(snapshot?.pctChg ?: 0.0))
                    Text(fmtPct(snapshot?.pctChg ?: 0.0), fontSize = 11.sp, color = pctColor(snapshot?.pctChg ?: 0.0))
                }
            }
        }
        if (error != null) item { ErrorCard(error!!) }
        if (bars.isNotEmpty()) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
                    Column(modifier = Modifier.padding(12.dp)) {
                        Text("分时走势（示例）", fontSize = 11.sp, color = Muted)
                        Sparkline(bars, Modifier.fillMaxWidth().height(110.dp).padding(top = 8.dp), pctColor(snapshot?.pctChg ?: 0.0))
                    }
                }
            }
        }
        prediction?.let { p ->
            item {
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF14243F)), shape = RoundedCornerShape(18.dp)) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text("综合预测 · ${horizonLabel(p.horizon)} · T+1 口径", fontSize = 11.sp, color = Color(0xFFA9C4EF))
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                            Text("${p.score.toInt()}", fontSize = 36.sp, fontWeight = FontWeight.ExtraBold, color = Color(0xFFB9D4FF))
                            Text("/100", fontSize = 11.sp, color = Muted, modifier = Modifier.padding(start = 2.dp, top = 14.dp))
                            Spacer(Modifier.width(14.dp))
                            Column {
                                Text("预期 ${signedPct(p.expectedReturn.point * 100)}", fontSize = 18.sp, fontWeight = FontWeight.Bold, color = Color(0xFFB9D4FF))
                                Text("历史同分位区间 ${signedPct(p.expectedReturn.low * 100)} ~ ${signedPct(p.expectedReturn.high * 100)}", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 3.dp))
                                Text("置信度 ${p.confidence.toInt()}（${p.confidenceLabel}）· 一致性 ${(p.modelAgreement * 100).toInt()}%", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 2.dp))
                            }
                        }
                        Text("模型投票", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                        p.modelVotes.forEach { v -> ModelVoteRow(v) }
                    }
                }
            }
            item { DriversCard(p.drivers) }
            item { RiskCard(p.riskFlags) }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Card(
                        colors = CardDefaults.cardColors(containerColor = CardBg),
                        shape = RoundedCornerShape(13.dp),
                        modifier = Modifier.weight(1f).clickable {
                            scope.launch {
                                runCatching { AlphaLensApi.addWatch(code) }
                                    .onSuccess { message = "已加入自选" }
                                    .onFailure { message = "操作失败：${it.message}" }
                            }
                        },
                    ) { Text("+ 加入自选", fontSize = 12.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(12.dp).fillMaxWidth()) }
                    Card(
                        colors = CardDefaults.cardColors(containerColor = Blue),
                        shape = RoundedCornerShape(13.dp),
                        modifier = Modifier.weight(1f).clickable {
                            scope.launch {
                                runCatching { AlphaLensApi.addAlert(code, "score_above", 85.0) }
                                    .onSuccess { message = "已创建示例提醒" }
                                    .onFailure { message = "操作失败：${it.message}" }
                            }
                        },
                    ) { Text("设置提醒", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = Color.White, modifier = Modifier.padding(12.dp).fillMaxWidth()) }
                }
            }
            message?.let { msg -> item { Text(msg, fontSize = 11.sp, color = DownGreen) } }
            item { Text("模型版本：${p.modelVersion} · 数据时间：${p.asOf} · ${p.disclaimer}", fontSize = 10.sp, color = Muted, lineHeight = 16.sp) }
        }
        if (prediction == null && error == null) item { LoadingCard("正在加载预测与解释…") }
    }
}

@Composable
private fun ModelVoteRow(v: ModelVote) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 3.dp)) {
        Text(v.displayName, fontSize = 10.sp, color = Color(0xFFB8C7DD), modifier = Modifier.width(90.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
        ScoreBar(v.score / 100.0, Modifier.weight(1f))
        Spacer(Modifier.width(8.dp))
        Text("${v.score.toInt()}", fontSize = 10.sp, color = Color(0xFFDBE8FF), modifier = Modifier.width(26.dp))
    }
}

@Composable
private fun DriversCard(drivers: List<FactorContribution>) {
    Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("预测依据", fontSize = 14.sp, fontWeight = FontWeight.Bold)
            Text("SHAP / 因子贡献（示例）", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 2.dp, bottom = 6.dp))
            drivers.forEach { d ->
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 4.dp)) {
                    Text(d.label, fontSize = 11.sp, color = Color(0xFFB8C7DD), modifier = Modifier.width(82.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    val positive = d.contribution >= 0
                    Box(modifier = Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(99.dp)).background(Color(0xFF223047))) {
                        Box(
                            modifier = Modifier.fillMaxWidth((kotlin.math.abs(d.contribution) / 0.45).coerceIn(0.05, 1.0).toFloat())
                                .height(8.dp).clip(RoundedCornerShape(99.dp)).background(if (positive) UpRed else DownGreen),
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Text((if (positive) "+" else "") + String.format("%.2f", d.contribution), fontSize = 10.sp, color = if (positive) UpRed else DownGreen, modifier = Modifier.width(40.dp))
                }
            }
        }
    }
}

@Composable
private fun RiskCard(flags: List<RiskFlag>) {
    Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("风险标签", fontSize = 14.sp, fontWeight = FontWeight.Bold)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 8.dp)) {
                flags.forEach { f -> Tag(f.label, Amber, Color(0xFF2D2618)) }
            }
            Text("风险标签为规则+模型输出；A 股 T+1、涨跌停、停牌与流动性约束已纳入研究口径。", fontSize = 10.sp, color = Muted, lineHeight = 15.sp, modifier = Modifier.padding(top = 8.dp))
        }
    }
}

@Composable
private fun WatchScreen(onOpen: (String) -> Unit) {
    var items by remember { mutableStateOf<List<WatchlistItem>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var reload by remember { mutableStateOf(0) }
    LaunchedEffect(reload) {
        error = null
        try {
            items = AlphaLensApi.getWatchlist()
        } catch (e: Exception) {
            error = e.message ?: "加载失败"
        }
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("自选", fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
                    Text("自选股 · 提醒 · 模拟组合（示例）", fontSize = 11.sp, color = Muted)
                }
                Pill("刷新", selected = false) { reload++ }
            }
        }
        if (error != null) item { ErrorCard(error!!) }
        items?.let { list ->
            items(list, key = { it.code }) { w ->
                Card(
                    colors = CardDefaults.cardColors(containerColor = CardBg),
                    shape = RoundedCornerShape(16.dp),
                    modifier = Modifier.fillMaxWidth().clickable { onOpen(w.code) },
                ) {
                    Row(modifier = Modifier.padding(13.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(w.name, fontSize = 14.sp, fontWeight = FontWeight.Bold)
                            Text("${w.code} · ${w.snapshot?.board ?: "—"} · ${w.prediction?.let { "${it.score.toInt()} 分 / ${it.confidenceLabel}置信" } ?: "暂无预测"}", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 3.dp))
                        }
                        Column(horizontalAlignment = Alignment.End) {
                            Text(fmt(w.snapshot?.price ?: 0.0), fontSize = 14.sp, fontWeight = FontWeight.Bold, color = pctColor(w.snapshot?.pctChg ?: 0.0))
                            Text(fmtPct(w.snapshot?.pctChg ?: 0.0), fontSize = 10.sp, color = pctColor(w.snapshot?.pctChg ?: 0.0), modifier = Modifier.padding(top = 2.dp))
                        }
                    }
                }
            }
        }
        if (items == null && error == null) item { LoadingCard("正在加载自选…") }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Text("模拟组合（P1）", fontSize = 14.sp, fontWeight = FontWeight.Bold)
                    Text("近 20 日模拟收益 +3.8%（示例） · 最大回撤 -2.1%（示例） · 单边 10bp / T+1", fontSize = 10.sp, color = Muted, lineHeight = 16.sp, modifier = Modifier.padding(top = 7.dp))
                    Text("MVP 不接实盘；模拟组合用于验证模型与成本假设。", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 5.dp))
                }
            }
        }
    }
}

@Composable
private fun ModelScreen() {
    var center by remember { mutableStateOf<ModelCenter?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) {
        try {
            center = AlphaLensApi.getModels()
        } catch (e: Exception) {
            error = e.message ?: "加载失败"
        }
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Column {
                Text("模型中心", fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
                Text("多模型集成 · 实时监控 · 版本可追溯", fontSize = 11.sp, color = Muted)
            }
        }
        if (error != null) item { ErrorCard(error!!) }
        center?.let { c ->
            item {
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF14243F)), shape = RoundedCornerShape(18.dp)) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text("集成：${c.ensembleMethod}", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        Text("版本 ${c.ensembleVersion} · ${c.regime.label} / ${c.regime.volatility}波动", fontSize = 10.sp, color = Color(0xFFB5C7E6), modifier = Modifier.padding(top = 4.dp))
                        Text("动态 ICIR 权重，单模型权重上限 40%，下限 5%；低置信信号降级为观察。", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 4.dp))
                    }
                }
            }
            c.backtest?.let { bt ->
                item {
                    Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Text("Walk-forward 回测（合成数据）", fontSize = 13.sp, fontWeight = FontWeight.Bold)
                            Text("${bt.data_source} · ${bt.n_stocks} 只 × ${bt.n_days} 日 · ${bt.n_features} 特征", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 3.dp))
                            bt.models["ridge"]?.let { m ->
                                Text("Ridge：IC ${String.format("%.3f", m.ic.mean_ic)} · RankIC ${String.format("%.3f", m.rank_ic.mean_ic)} · 年化 ${String.format("%.1f%%", m.backtest.annualized_return * 100)}", fontSize = 10.sp, color = Color(0xFFB8C7DD), modifier = Modifier.padding(top = 6.dp))
                            }
                            bt.models["momentum"]?.let { m ->
                                Text("Momentum：IC ${String.format("%.3f", m.ic.mean_ic)} · RankIC ${String.format("%.3f", m.rank_ic.mean_ic)} · 年化 ${String.format("%.1f%%", m.backtest.annualized_return * 100)}", fontSize = 10.sp, color = Color(0xFFB8C7DD), modifier = Modifier.padding(top = 3.dp))
                            }
                            Text(bt.note, fontSize = 10.sp, color = Muted, lineHeight = 15.sp, modifier = Modifier.padding(top = 6.dp))
                        }
                    }
                }
            }
            items(c.models, key = { it.modelId }) { m -> ModelCard(m) }
            item { Text(c.disclaimer, fontSize = 10.sp, color = Muted, lineHeight = 16.sp) }
        }
        if (center == null && error == null) item { LoadingCard("正在加载模型状态…") }
    }
}

@Composable
private fun ModelCard(m: com.alphalens.app.data.ModelStatus) {
    Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.Top) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("${m.displayName} ${m.version}", fontSize = 13.sp, fontWeight = FontWeight.Bold)
                    Text(m.note, fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 3.dp))
                }
                Tag(
                    when (m.status) { "active" -> "Active"; "shadow" -> "Shadow"; "degraded" -> "Degraded"; else -> m.status },
                    when (m.status) { "active" -> DownGreen; "shadow" -> Purple; "degraded" -> Amber; else -> Muted },
                    Color(0xFF1A2A40),
                )
            }
            Row(modifier = Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                Metric("权重", "${(m.weight * 100).toInt()}%")
                Metric("实时 IC", String.format("%.3f", m.ic))
                Metric("RankIC", String.format("%.3f", m.rankIc))
                Metric("P95 延迟", "${m.latencyP95Ms}ms")
            }
            Text("覆盖率 ${(m.coverage * 100).toInt()}% · ICIR ${String.format("%.2f", m.icir)}", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 8.dp))
        }
    }
}

@Composable
private fun Metric(k: String, v: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(k, fontSize = 9.sp, color = Muted)
        Text(v, fontSize = 12.sp, fontWeight = FontWeight.Bold, color = Color(0xFFDBE8FF), modifier = Modifier.padding(top = 3.dp))
    }
}

@Composable
private fun ProfileScreen(onServerSaved: () -> Unit) {
    val context = LocalContext.current
    var serverUrl by remember { mutableStateOf(ServerConfig.baseUrl(context)) }
    var accessToken by remember { mutableStateOf(ServerConfig.token(context)) }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Column {
                Text("我的", fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
                Text("账号 · 偏好 · 合规", fontSize = 11.sp, color = Muted)
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Text("后端服务器地址（个人使用）", fontSize = 14.sp, fontWeight = FontWeight.Bold)
                    Text("手机与电脑需在同一 Wi-Fi；电脑运行 backend/server.py --host 0.0.0.0 --port 8000", fontSize = 10.sp, color = Muted, lineHeight = 15.sp, modifier = Modifier.padding(top = 4.dp))
                    OutlinedTextField(
                        value = serverUrl,
                        onValueChange = { serverUrl = it },
                        singleLine = true,
                        label = { Text("例如 http://192.168.1.100:8000") },
                        modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
                    )
                    OutlinedTextField(
                        value = accessToken,
                        onValueChange = { accessToken = it },
                        singleLine = true,
                        label = { Text("访问令牌（本地默认 demo；云端后端填写 ALPHALENS_API_TOKEN）") },
                        modifier = Modifier.fillMaxWidth().padding(top = 6.dp),
                    )
                    Button(
                        onClick = {
                            ServerConfig.setBaseUrl(context, serverUrl)
                            ServerConfig.setToken(context, accessToken)
                            AlphaLensApi.setBaseUrl(ServerConfig.baseUrl(context))
                            AlphaLensApi.setAuthToken(ServerConfig.token(context))
                            onServerSaved()
                        },
                        modifier = Modifier.padding(top = 8.dp),
                    ) { Text("保存并返回首页") }
                }
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Text("研究用户 · 示例", fontSize = 14.sp, fontWeight = FontWeight.Bold)
                    Text("游客/设备绑定 · 数据最小化采集", fontSize = 10.sp, color = Muted, modifier = Modifier.padding(top = 3.dp))
                }
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Text("刷新与展示", fontSize = 14.sp, fontWeight = FontWeight.Bold)
                    ProfileRow("行情刷新", "交易时段 3s；后台停止")
                    ProfileRow("预测刷新", "全市场 30s；详情 10s")
                    ProfileRow("深色模式", "默认开启")
                }
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(18.dp)) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Text("合规与隐私", fontSize = 14.sp, fontWeight = FontWeight.Bold)
                    ProfileRow("风险揭示书", "查看 ›")
                    ProfileRow("数据来源与延迟说明", "查看 ›")
                    ProfileRow("隐私政策 / 第三方 SDK", "查看 ›")
                    ProfileRow("注销账号 / 导出数据", "查看 ›")
                }
            }
        }
        item { Text("AlphaLens MVP v0.1 · 不提供个性化投资建议、不承诺收益、不执行实盘交易。当前为 MOCK 示例数据。", fontSize = 10.sp, color = Muted, lineHeight = 16.sp) }
    }
}

@Composable
private fun ProfileRow(k: String, v: String) {
    Row(modifier = Modifier.fillMaxWidth().padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(k, fontSize = 12.sp, color = Color(0xFFD5E1F5), modifier = Modifier.weight(1f))
        Text(v, fontSize = 10.sp, color = Muted)
    }
}

@Composable
private fun Pill(label: String, selected: Boolean, onClick: () -> Unit) {
    Card(
        colors = CardDefaults.cardColors(containerColor = if (selected) Color(0xFF1D3A63) else CardBg),
        shape = RoundedCornerShape(99.dp),
        modifier = Modifier.clickable { onClick() },
    ) { Text(label, fontSize = 11.sp, color = if (selected) Color.White else Color(0xFF9FB0CA), modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp)) }
}

@Composable
private fun Tag(text: String, color: Color, bg: Color) {
    Box(modifier = Modifier.clip(RoundedCornerShape(6.dp)).background(bg)) {
        Text(text, fontSize = 10.sp, color = color, modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp))
    }
}

@Composable
private fun ErrorCard(message: String) {
    Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF2A1B1B)), shape = RoundedCornerShape(14.dp)) {
        Column(modifier = Modifier.padding(13.dp)) {
            Text("无法获取后端数据", fontSize = 12.sp, fontWeight = FontWeight.Bold, color = Color(0xFFFFB4B4))
            Text("$message\n请先运行：python android-app/backend/server.py --port 8000（模拟器使用 10.0.2.2）", fontSize = 10.sp, color = Color(0xFFE2B8B8), lineHeight = 16.sp, modifier = Modifier.padding(top = 4.dp))
        }
    }
}

@Composable
private fun LoadingCard(text: String) {
    Card(colors = CardDefaults.cardColors(containerColor = CardBg), shape = RoundedCornerShape(14.dp)) {
        Text(text, fontSize = 11.sp, color = Muted, modifier = Modifier.padding(14.dp))
    }
}

@Composable
private fun Disclaimer() {
    Text("预测为统计模型输出，存在失效与漂移风险；历史表现不代表未来收益。A 股 T+1、涨跌停、停牌与流动性约束已纳入研究口径，但不构成交易建议。", fontSize = 10.sp, color = Color(0xFF66758F), lineHeight = 16.sp, modifier = Modifier.padding(top = 4.dp))
}

private fun fmt(v: Double): String = String.format("%.2f", v)
private fun fmtPct(v: Double): String = (if (v > 0) "+" else "") + String.format("%.2f", v) + "%"
private fun signedPct(v: Double): String = (if (v > 0) "+" else "") + String.format("%.2f", v) + "%"
private fun pctColor(v: Double): Color = if (v > 0) UpRed else if (v < 0) DownGreen else Muted
private fun confLabel(v: Double): String = if (v >= 70) "高" else if (v >= 55) "中" else "低"
private fun horizonLabel(h: String): String = when (h) { "5d" -> "5日"; "20d" -> "20日"; else -> "次日" }
private fun statusLabel(s: String): String = when (s) {
    "trading" -> "交易中"
    "pre_open" -> "盘前"
    "call_auction" -> "集合竞价"
    "lunch_break" -> "午休"
    "closed" -> "已收盘"
    "non_trading_day" -> "非交易日"
    else -> s
}
private fun liveLabel(s: String): String = when (s) {
    "connected" -> "实时流已连接"
    "reconnecting" -> "实时流重连中"
    else -> "实时流连接中"
}
