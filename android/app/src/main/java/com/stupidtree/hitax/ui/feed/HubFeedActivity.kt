package com.stupidtree.hitax.ui.feed

import android.os.Bundle
import android.text.InputType
import android.view.View
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.chip.Chip
import com.stupidtree.hitax.R
import com.stupidtree.hitax.databinding.ActivityHubFeedBinding
import com.stupidtree.style.base.BaseActivity

/**
 * 「校园信息」列表页：小工具 → 校园信息。
 *
 * 数据来自 sysu-info-hub 的 `/api/v1/articles`，右上角菜单可改服务器地址
 * （默认取 BuildConfig.HUB_BASE_URL，改地址会清空设备令牌）。
 */
class HubFeedActivity : BaseActivity<HubFeedViewModel, ActivityHubFeedBinding>() {

    private lateinit var adapter: HubFeedAdapter
    private var chipsRendered = false
    private var renderedCategories: List<String> = emptyList()
    private var renderedSelected: String? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setToolbarActionBack(binding.toolbar)
    }

    override fun initViewBinding(): ActivityHubFeedBinding =
        ActivityHubFeedBinding.inflate(layoutInflater)

    override fun getViewModelClass(): Class<HubFeedViewModel> =
        HubFeedViewModel::class.java

    override fun initViews() {
        adapter = HubFeedAdapter { article ->
            viewModel.markRead(article)
            startActivity(HubArticleActivity.intentOf(this, article.id))
        }
        binding.list.layoutManager = LinearLayoutManager(this)
        binding.list.adapter = adapter
        binding.list.addOnScrollListener(object : RecyclerView.OnScrollListener() {
            override fun onScrolled(recyclerView: RecyclerView, dx: Int, dy: Int) {
                if (!recyclerView.canScrollVertically(1)) viewModel.loadMore()
            }
        })
        binding.refresh.setOnRefreshListener { viewModel.refresh() }

        binding.toolbar.inflateMenu(R.menu.menu_hub_feed)
        binding.toolbar.setOnMenuItemClickListener { item ->
            when (item.itemId) {
                R.id.action_hub_refresh -> {
                    viewModel.refresh()
                    true
                }

                R.id.action_hub_server -> {
                    showServerDialog()
                    true
                }

                else -> false
            }
        }

        viewModel.state.observe(this) { render(it) }
    }

    private fun render(state: HubFeedViewModel.UiState) {
        adapter.submit(state.items)
        binding.refresh.isRefreshing = state.loading
        binding.progress.visibility =
            if (state.loading && state.items.isEmpty()) View.VISIBLE else View.GONE

        val showEmpty = !state.loading && state.items.isEmpty()
        binding.empty.visibility = if (showEmpty) View.VISIBLE else View.GONE
        binding.empty.text = state.error?.let {
            getString(R.string.hub_load_failed, it)
        } ?: getString(R.string.hub_empty)

        val loadMoreError = state.loadMoreFailedMessage
        if (loadMoreError != null) {
            Toast.makeText(
                this,
                getString(R.string.hub_load_more_failed, loadMoreError),
                Toast.LENGTH_SHORT,
            ).show()
            viewModel.clearLoadMoreError()
        }

        renderChips(state.categories, state.selectedCategory)
    }

    private fun renderChips(categories: List<String>, selected: String?) {
        if (chipsRendered && categories == renderedCategories &&
            selected == renderedSelected
        ) {
            return
        }
        chipsRendered = true
        renderedCategories = categories
        renderedSelected = selected
        binding.chips.removeAllViews()
        binding.chips.addView(
            buildChip(getString(R.string.hub_category_all), null, selected == null),
        )
        categories.forEach { category ->
            binding.chips.addView(
                buildChip(category, category, category == selected),
            )
        }
    }

    private fun buildChip(label: String, value: String?, checked: Boolean): Chip {
        val chip = Chip(this)
        chip.text = label
        chip.isCheckable = true
        chip.isChecked = checked
        chip.isClickable = true
        // 监听器必须在 isChecked 之后设置，否则重建列表时会触发一次多余的刷新。
        chip.setOnCheckedChangeListener { _, isChecked ->
            if (isChecked) viewModel.selectCategory(value)
        }
        return chip
    }

    private fun showServerDialog() {
        val density = resources.displayMetrics.density
        val padding = (20 * density).toInt()
        val input = EditText(this).apply {
            setText(viewModel.baseUrl)
            setSelection(text.length)
            hint = getString(R.string.hub_server_hint)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setSingleLine()
        }
        val container = FrameLayout(this).apply {
            setPadding(padding, padding / 2, padding, 0)
            addView(
                input,
                FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT,
                    FrameLayout.LayoutParams.WRAP_CONTENT,
                ),
            )
        }

        AlertDialog.Builder(this)
            .setTitle(R.string.hub_server_title)
            .setView(container)
            .setPositiveButton(android.R.string.ok) { _, _ ->
                viewModel.setBaseUrl(input.text.toString())
                Toast.makeText(this, R.string.hub_server_saved, Toast.LENGTH_SHORT).show()
            }
            .setNeutralButton(R.string.hub_server_reset) { _, _ ->
                viewModel.setBaseUrl("")
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }
}
