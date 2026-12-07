package com.stupidtree.hitax.ui.feed

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.LiveData
import androidx.lifecycle.MutableLiveData
import com.stupidtree.hitax.data.source.web.hub.HubArticle
import com.stupidtree.hitax.data.source.web.hub.HubRepository

/**
 * 「校园信息」列表页的状态机。
 *
 * 单页数据量很小（校园通知级别的量级），所以列表整体放进一个 UiState，
 * Activity 只负责把 UiState 渲染出来；分页用 offset 游标，滑到底自动加载下一页。
 */
class HubFeedViewModel(app: Application) : AndroidViewModel(app) {

    data class UiState(
        val items: List<HubArticle> = emptyList(),
        val loading: Boolean = false,
        val loadingMore: Boolean = false,
        val error: String? = null,
        val loadMoreFailedMessage: String? = null,
        val categories: List<String> = emptyList(),
        val selectedCategory: String? = null,
        val total: Int = 0,
        val endReached: Boolean = true,
    )

    private val repository = HubRepository.getInstance(app)
    private val _state = MutableLiveData(UiState())
    val state: LiveData<UiState> = _state
    private var offset = 0

    init {
        refresh()
    }

    val baseUrl: String
        get() = repository.baseUrl

    fun setBaseUrl(raw: String) {
        repository.setBaseUrl(raw)
        refresh()
    }

    fun selectCategory(category: String?) {
        _state.value = (_state.value ?: UiState()).copy(selectedCategory = category)
        refresh()
    }

    fun refresh() {
        val current = _state.value ?: UiState()
        val generation = beginRequest()
        _state.value = current.copy(
            loading = true,
            loadingMore = false,
            error = null,
            loadMoreFailedMessage = null,
            endReached = false,
        )
        offset = 0
        loadCategories(generation)

        repository.loadArticles(current.selectedCategory, 0, PAGE_SIZE) { list, error ->
            if (isStale(generation)) return@loadArticles
            val latest = _state.value ?: UiState()
            if (list == null) {
                _state.value = latest.copy(loading = false, error = error)
                return@loadArticles
            }
            offset = list.items.size
            _state.value = latest.copy(
                loading = false,
                items = list.items,
                total = list.total,
                error = null,
                endReached = list.items.size >= list.total ||
                    list.items.size < PAGE_SIZE,
            )
        }
    }

    fun loadMore() {
        val current = _state.value ?: UiState()
        if (current.loading || current.loadingMore || current.endReached) return
        val generation = requestGeneration
        _state.value = current.copy(loadingMore = true, error = null)
        repository.loadArticles(
            current.selectedCategory,
            offset,
            PAGE_SIZE,
        ) { list, error ->
            // A refresh that started after this request owns the state now.
            if (isStale(generation)) return@loadArticles
            val latest = _state.value ?: UiState()
            if (list == null) {
                _state.value = latest.copy(
                    loadingMore = false,
                    loadMoreFailedMessage = error,
                )
                return@loadArticles
            }
            val known = latest.items.map { it.id }.toSet()
            val merged = latest.items + list.items.filter { it.id !in known }
            offset = merged.size
            _state.value = latest.copy(
                loadingMore = false,
                items = merged,
                total = list.total,
                endReached = list.items.size < PAGE_SIZE ||
                    merged.size >= list.total,
            )
        }
    }

    /** 打开详情后把列表里的这一条同步成已读，避免返回列表还显示未读圆点。 */
    fun markRead(article: HubArticle) {
        if (article.isRead == true) return
        repository.updateState(article.id, isRead = true, isStarred = null) { state, _ ->
            if (state != null) {
                updateLocal(article.id) { it.copy(isRead = true) }
            }
        }
    }

    /** 加载更多的失败提示只弹一次，Activity 消费后清空。 */
    fun clearLoadMoreError() {
        val current = _state.value ?: return
        if (current.loadMoreFailedMessage == null) return
        _state.value = current.copy(loadMoreFailedMessage = null)
    }

    private fun loadCategories(generation: Int) {
        repository.loadCategories { categories, _ ->
            if (categories == null || isStale(generation)) return@loadCategories
            val latest = _state.value ?: UiState()
            _state.value = latest.copy(categories = categories)
        }
    }

    /**
     * Bumped on every refresh. Responses carry the generation they were started
     * with, so a slow category switch or a stale "load more" cannot overwrite a
     * newer result.
     */
    private var requestGeneration = 0

    private fun beginRequest(): Int {
        requestGeneration += 1
        return requestGeneration
    }

    private fun isStale(generation: Int): Boolean = generation != requestGeneration

    private fun updateLocal(id: Int, transform: (HubArticle) -> HubArticle) {
        val current = _state.value ?: return
        _state.value = current.copy(
            items = current.items.map { if (it.id == id) transform(it) else it },
        )
    }

    companion object {
        private const val PAGE_SIZE = 20
    }
}
