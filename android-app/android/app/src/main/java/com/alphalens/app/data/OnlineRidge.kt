package com.alphalens.app.data

import kotlinx.serialization.Serializable
import kotlin.math.abs

@Serializable
data class OnlineRidgeState(
    val nFeatures: Int,
    val alpha: Double,
    val forgetting: Double,
    val errorClip: Double,
    val weights: List<Double>,
    val covariance: List<Double>,
    val nUpdates: Int,
)

/**
 * 手机本地 RLS 线性在线学习（对应 Python ashare/online.py 的 OnlineRidge）。
 * 仅对线性/线性头模型增量更新；树模型不在这里更新。
 */
class OnlineRidge(
    val nFeatures: Int,
    val alpha: Double = 1.0,
    val forgetting: Double = 0.985,
    val errorClip: Double = 0.2,
) {
    private val nw = nFeatures + 1 // 最后一维为截距
    var weights: DoubleArray = DoubleArray(nw)
        private set
    var covariance: Array<DoubleArray> = Array(nw) { i -> DoubleArray(nw) { j -> if (i == j) 1.0 / alpha else 0.0 } }
        private set
    var nUpdates: Int = 0
        private set

    private fun augment(x: DoubleArray): DoubleArray {
        val out = DoubleArray(nw)
        for (i in 0 until nFeatures) out[i] = x[i].coerceIn(-3.0, 3.0)
        out[nFeatures] = 1.0
        return out
    }

    fun predict(x: DoubleArray): Double {
        val xa = augment(x)
        var s = 0.0
        for (i in 0 until nw) s += xa[i] * weights[i]
        return s
    }

    fun update(x: DoubleArray, y: Double) {
        if (!y.isFinite()) return
        val xa = augment(x)
        var pred = 0.0
        for (i in 0 until nw) pred += xa[i] * weights[i]
        val err = (y - pred).coerceIn(-errorClip, errorClip)
        val px = DoubleArray(nw)
        for (i in 0 until nw) {
            var s = 0.0
            for (j in 0 until nw) s += covariance[i][j] * xa[j]
            px[i] = s
        }
        var denom = 1.0
        for (i in 0 until nw) denom += xa[i] * px[i]
        if (!denom.isFinite() || abs(denom) < 1e-12) return
        val gain = DoubleArray(nw) { px[it] / denom }
        for (i in 0 until nw) weights[i] += gain[i] * err
        for (i in 0 until nw) {
            for (j in 0 until nw) {
                covariance[i][j] = (covariance[i][j] - gain[i] * px[j]) / forgetting
            }
        }
        nUpdates++
    }

    fun state(): OnlineRidgeState = OnlineRidgeState(
        nFeatures = nFeatures,
        alpha = alpha,
        forgetting = forgetting,
        errorClip = errorClip,
        weights = weights.toList(),
        covariance = covariance.flatMap { it.toList() },
        nUpdates = nUpdates,
    )

    companion object {
        fun fromState(state: OnlineRidgeState): OnlineRidge {
            val m = OnlineRidge(state.nFeatures, state.alpha, state.forgetting, state.errorClip)
            m.weights = state.weights.toDoubleArray()
            val nw = state.nFeatures + 1
            m.covariance = Array(nw) { i -> DoubleArray(nw) { j -> state.covariance[i * nw + j] } }
            m.nUpdates = state.nUpdates
            return m
        }
    }
}
