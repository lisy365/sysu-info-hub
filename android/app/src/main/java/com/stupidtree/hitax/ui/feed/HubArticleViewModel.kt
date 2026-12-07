package com.stupidtree.hitax.ui.feed

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.LiveData
import androidx.lifecycle.MutableLiveData
import com.stupidtree.hitax.data.source.web.hub.HubArticle
import com.stupidtree.hitax.data.source.web.hub.HubRepository

/**
 * 「校园信息」详情页：拉单条、自动标已读、收藏切换。
 *
 * 已读/收藏都是**本设备**的状态（服务端 article_states 按 device_id 存），
 * 不会影响其他设备，也不会改动共享的 articles 行。
 */
class HubArticleViewModel(app: Application) : AndroidViewModel(app) {

    private val repository = HubRepository.getInstance(app)

    private val _article = MutableLiveData<HubArticle?>()
    val article: LiveData<HubArticle?> = _article

    private val _error = MutableLiveData<String?>()
    val error: LiveData<String?> = _error

    fun load(id: Int, markReadWhenLoaded: Boolean) {
        if (id <= 0) {
            _error.value = "缺少条目 id"
            return
        }
        repository.loadArticle(id) { article, message ->
            if (article == null) {
                _error.value = message
                return@loadArticle
            }
            _article.value = article
            if (markReadWhenLoaded && article.isRead != true) {
                markRead(article.id)
            }
        }
    }

    fun markRead(id: Int) {
        repository.updateState(id, isRead = true, isStarred = null) { state, _ ->
            if (state != null) {
                _article.value = _article.value?.copy(
                    isRead = state.isRead,
                    isStarred = state.isStarred,
                )
            }
        }
    }

    fun toggleStar() {
        val current = _article.value ?: return
        val target = current.isStarred != true
        repository.updateState(
            current.id,
            isRead = null,
            isStarred = target,
        ) { state, message ->
            if (state == null) {
                _error.value = message
                return@updateState
            }
            _article.value = current.copy(
                isRead = state.isRead,
                isStarred = state.isStarred,
            )
        }
    }
}
