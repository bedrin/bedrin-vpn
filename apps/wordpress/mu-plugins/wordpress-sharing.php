<?php
/**
 * Plugin Name: Bedrin social links
 * Description: Two native share links and the blog's existing social previews.
 * License: GPL-2.0-or-later
 */
defined('ABSPATH') || exit;

function bedrin_share_urls($post_id) {
    $settings = get_option('mashsb_settings', array());
    $title = get_post_meta($post_id, 'mashsb_custom_tweet', true) ?: get_the_title($post_id);
    $title = html_entity_decode(wp_strip_all_tags($title), ENT_QUOTES, 'UTF-8');
    $url = get_permalink($post_id);
    return array(
        'facebook' => 'https://www.facebook.com/sharer/sharer.php?' . http_build_query(
            array('u' => $url), '', '&', PHP_QUERY_RFC3986
        ),
        'twitter' => 'https://twitter.com/intent/tweet?' . http_build_query(
            array('text' => $title, 'url' => $url,
                'via' => ltrim($settings['mashsharer_hashtag'] ?? '', '@')),
            '', '&', PHP_QUERY_RFC3986
        ),
    );
}

add_action('wp_enqueue_scripts', function () {
    if (!defined('MASHSB_VERSION') && is_singular('post')) {
        // Preserved GPL static CSS contains the original icons as inline fonts.
        wp_enqueue_style('bedrin-sharing', content_url('/mu-plugins/bedrin-sharing.css'), array(), '1');
    }
});

add_filter('the_content', function ($content) {
    if (defined('MASHSB_VERSION') || !is_singular('post') || !in_the_loop() || !is_main_query()) {
        return $content;
    }
    $html = '<aside class="mashsb-container mashsb-main mashsb-stretched"><div class="mashsb-box"><div class="mashsb-buttons">';
    foreach (bedrin_share_urls(get_the_ID()) as $network => $url) {
        $inert = defined('BEDRIN_STAGING') && BEDRIN_STAGING;
        $attrs = $inert
            ? ' aria-disabled="true" data-local-inert="sharing" onclick="event.preventDefault(); event.stopImmediatePropagation(); return false;"'
            : ' target="_blank"';
        $html .= '<a class="mashicon-' . esc_attr($network) . ' mash-small mash-nomargin mashsb-noshadow" rel="noopener noreferrer nofollow" href="'
            . esc_url($inert ? '#' : $url) . '"' . $attrs . '><span class="icon"></span><span class="text">'
            . ($network === 'facebook' ? 'Share' : 'Tweet') . '</span></a>';
    }
    return $content . $html . '</div></div><div style="clear:both;"></div></aside>';
}, 10);

add_action('wp_head', function () {
    if (defined('MASHSB_VERSION') || !is_singular()) {
        return;
    }
    $post = get_queried_object();
    $settings = get_option('mashsb_settings', array());
    $custom = get_post_meta($post->ID);
    $title = get_the_title($post);
    $description = $post->post_excerpt;
    if (!$description) {
        // Keep the old 35-word preview, without appending an ellipsis.
        $words = explode(' ', strip_tags(strip_shortcodes($post->post_content)), 36);
        if (count($words) > 35) {
            array_pop($words);
        }
        $description = trim(wp_strip_all_tags(implode(' ', $words)));
    }
    $featured = get_post_thumbnail_id($post);
    $og_image = (int) ($custom['mashsb_og_image'][0] ?? 0) ?: $featured;
    $properties = array(
        'og:type' => ($custom['mashsb_og_type'][0] ?? '') ?: 'article',
        'og:title' => ($custom['mashsb_og_title'][0] ?? '') ?: $title,
        'og:description' => ($custom['mashsb_og_description'][0] ?? '') ?: $description,
        'og:image' => wp_get_attachment_url($og_image),
        'og:url' => get_permalink($post),
        'og:site_name' => get_bloginfo('name'),
        'article:published_time' => get_post_time('c', false, $post),
        'article:modified_time' => get_post_modified_time('c', false, $post),
        'og:updated_time' => get_post_modified_time('c', false, $post),
        'article:author' => get_the_author_meta('mashsb_fb_author', $post->post_author),
        'article:publisher' => $settings['fb_publisher_url'] ?? '',
    );
    $image_meta = wp_get_attachment_metadata($og_image);
    if ($image_meta) {
        $properties['og:image:width'] = $image_meta['width'];
        $properties['og:image:height'] = $image_meta['height'];
    }
    $twitter = array(
        'twitter:card' => $featured ? 'summary_large_image' : 'summary',
        'twitter:title' => ($custom['mashsb_custom_tweet'][0] ?? '') ?: $title,
        'twitter:description' => $description,
        'twitter:image' => wp_get_attachment_url($featured),
        'twitter:site' => '@' . ltrim($settings['mashsharer_hashtag'] ?? '', '@'),
        'twitter:creator' => get_the_author_meta('mashsb_twitter_handle', $post->post_author),
    );
    foreach (array('property' => $properties, 'name' => $twitter) as $attribute => $tags) {
        foreach ($tags as $name => $value) {
            if (($value !== '' && $value !== false) || $name === 'twitter:description') {
                $value = preg_replace('/\r|\n/', ' ', (string) $value);
                echo '<meta ' . $attribute . '="' . esc_attr($name) . '" content="'
                    . esc_attr(html_entity_decode($value, ENT_QUOTES, 'UTF-8')) . '">' . "\n";
            }
        }
    }
}, 1);
