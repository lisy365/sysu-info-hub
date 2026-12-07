package com.stupidtree.hitax.ui.feed

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.widget.Toast
import com.stupidtree.hitax.R
import com.stupidtree.hitax.data.source.web.hub.HubArticle
import com.stupidtree.hitax.databinding.ActivityHubArticleBinding
import com.stupidtree.style.base.BaseActivity

/**
 * 「校园信息」详情页：标题 / 来源 / 正文 + 打开原文 + 收藏。
 *
 * 打开即自动标为已读（本设备维度）；收藏状态同样只影响本设备。
 */
class HubArticleActivity :
    BaseActivity<HubArticleViewModel, ActivityHubArticleBinding>() {

    private val articleId: Int by lazy {
        intent.getIntExtra(EXTRA_ARTICLE_ID, 0)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setToolbarActionBack(binding.toolbar)
    }

    override fun initViewBinding(): ActivityHubArticleBinding =
        ActivityHubArticleBinding.inflate(layoutInflater)

    override fun getViewModelClass(): Class<HubArticleViewModel> =
        HubArticleViewModel::class.java

    override fun initViews() {
        binding.progress.visibility = View.VISIBLE
        binding.contentContainer.visibility = View.GONE
        binding.star.isEnabled = false
        binding.open.isEnabled = false

        binding.star.setOnClickListener { viewModel.toggleStar() }
        binding.open.setOnClickListener { openSource() }

        viewModel.article.observe(this) { render(it) }
        viewModel.error.observe(this) { message ->
            if (message.isNullOrBlank()) return@observe
            binding.progress.visibility = View.GONE
            binding.status.visibility = View.VISIBLE
            binding.status.text = getString(R.string.hub_load_failed, message)
        }
    }

    override fun onStart() {
        super.onStart()
        if (viewModel.article.value == null) {
            viewModel.load(articleId, markReadWhenLoaded = true)
        }
    }

    private fun render(article: HubArticle?) {
        binding.progress.visibility = View.GONE
        if (article == null) {
            binding.contentContainer.visibility = View.GONE
            binding.status.visibility = View.VISIBLE
            binding.status.text = getString(R.string.hub_empty)
            return
        }
        binding.status.visibility = View.GONE
        binding.contentContainer.visibility = View.VISIBLE

        binding.title.text = article.title
        binding.meta.text = listOfNotNull(
            article.sourceLabel,
            article.categoryLabel,
            article.displayDate.ifBlank { null },
        ).joinToString(" · ")

        val summary = article.summary?.takeIf { it.isNotBlank() }
        binding.summary.visibility = if (summary == null) View.GONE else View.VISIBLE
        binding.summary.text = summary.orEmpty()

        binding.content.text = article.content?.takeIf { it.isNotBlank() }
            ?: getString(R.string.hub_no_content)

        binding.star.isEnabled = true
        binding.star.text = getString(
            if (article.isStarred == true) R.string.hub_unstar else R.string.hub_star,
        )
        binding.open.isEnabled = !article.url.isNullOrBlank()
    }

    private fun openSource() {
        val url = viewModel.article.value?.url
        if (url.isNullOrBlank()) {
            Toast.makeText(this, R.string.hub_no_url, Toast.LENGTH_SHORT).show()
            return
        }
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        } catch (e: Exception) {
            Toast.makeText(this, R.string.hub_open_failed, Toast.LENGTH_SHORT).show()
        }
    }

    companion object {
        private const val EXTRA_ARTICLE_ID = "hub_article_id"

        fun intentOf(context: Context, articleId: Int): Intent =
            Intent(context, HubArticleActivity::class.java)
                .putExtra(EXTRA_ARTICLE_ID, articleId)
    }
}
