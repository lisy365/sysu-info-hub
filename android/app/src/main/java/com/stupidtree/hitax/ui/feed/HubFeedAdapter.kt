package com.stupidtree.hitax.ui.feed

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import androidx.recyclerview.widget.RecyclerView
import com.stupidtree.hitax.data.source.web.hub.HubArticle
import com.stupidtree.hitax.databinding.ItemHubArticleBinding

/**
 * 「校园信息」列表适配器。
 *
 * 数据量小（一次 20 条），用 notifyDataSetChanged 即可；
 * 未读用左侧圆点表示，已读条目文字降低透明度。
 */
class HubFeedAdapter(
    private val onClick: (HubArticle) -> Unit,
) : RecyclerView.Adapter<HubFeedAdapter.Holder>() {

    private val items = mutableListOf<HubArticle>()

    fun submit(list: List<HubArticle>) {
        items.clear()
        items.addAll(list)
        notifyDataSetChanged()
    }

    override fun getItemCount(): Int = items.size

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): Holder =
        Holder(
            ItemHubArticleBinding.inflate(
                LayoutInflater.from(parent.context),
                parent,
                false,
            ),
        )

    override fun onBindViewHolder(holder: Holder, position: Int) {
        val item = items[position]
        with(holder.binding) {
            title.text = item.title
            meta.text = listOfNotNull(
                item.sourceLabel,
                item.categoryLabel,
                item.displayDate.ifBlank { null },
            ).joinToString(" · ")

            val preview = item.summary?.takeIf { it.isNotBlank() }
                ?: item.content?.trim()?.take(160)?.takeIf { it.isNotBlank() }
            summary.text = preview.orEmpty()
            summary.visibility = if (preview == null) View.GONE else View.VISIBLE

            val read = item.isRead == true
            unread.visibility = if (read) View.INVISIBLE else View.VISIBLE
            title.alpha = if (read) 0.6f else 1f
            root.setOnClickListener { onClick(item) }
        }
    }

    class Holder(val binding: ItemHubArticleBinding) :
        RecyclerView.ViewHolder(binding.root)
}
