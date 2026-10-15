<?php
/** Plugin Name: Bedrin site safeguards */
defined('ABSPATH') || exit;

// Default to isolation if the environment has not been identified explicitly.
if (!defined('BEDRIN_STAGING') || BEDRIN_STAGING) {
    add_filter('pre_http_request', function ($pre, $args, $url) {
        if (defined('BEDRIN_RESEND_ENABLED') && BEDRIN_RESEND_ENABLED &&
            defined('WP_CLI') && WP_CLI &&
            defined('BEDRIN_STAGING_MAIL_TEST') && BEDRIN_STAGING_MAIL_TEST === true &&
            $url === 'https://api.resend.com/emails' && ($args['method'] ?? '') === 'POST') {
            return $pre;
        }
        return new WP_Error('local_clone_outbound_disabled', 'Outbound HTTP is disabled in the local clone.');
    }, PHP_INT_MAX, 3);

    add_action('phpmailer_init', function ($mailer) {
        $mailer->isSendmail();
        $mailer->Sendmail = '/bin/false';
    }, PHP_INT_MAX);
}

// Serve the theme's original font families locally without editing its files.
add_filter('style_loader_src', function ($src, $handle) {
    return $handle === 'yosemite-fonts' ? home_url('/local-assets/yosemite-fonts.css') : $src;
}, 10, 2);

// This captured newsletter widget loads a second jQuery, then calls
// noConflict(true). With its external script blocked, that removes WP jQuery.
// Keep the widget's HTML/styles; remove only its scripts and submission action.
add_filter('widget_text', function ($text) {
    if (strpos($text, 'id="mc_embed_signup"') === false) {
        return $text;
    }
    $text = preg_replace('~<script\b[^>]*>.*?</script>~is', '', $text);
    return preg_replace_callback('~<form\b[^>]*>~i', function ($match) {
        $tag = preg_replace('~\s(?:action|target|onsubmit)\s*=\s*(["\']).*?\1~is', '', $match[0]);
        return substr($tag, 0, -1) . ' action="#" data-local-inert="newsletter" onsubmit="return false;">';
    }, $text);
}, PHP_INT_MAX);

// Use Mashsharer's native output filter; keep anchor classes and child markup.
// The harmless href also covers middle-click/copy-link. Stop plugin click
// handlers explicitly: CSP and an internal network cannot prevent a popup.
add_filter('mashsb_output_buttons', function ($html) {
    return preg_replace_callback('~<a\b(?=[^>]*\bclass=["\'][^"\']*\bmashicon-(?:facebook|twitter)\b)[^>]*>~i', function ($match) {
        $tag = preg_replace('~\s(?:href|target|onclick)\s*=\s*(["\']).*?\1~is', '', $match[0]);
        return substr($tag, 0, -1) . ' href="#" aria-disabled="true" data-local-inert="sharing" onclick="event.preventDefault(); event.stopImmediatePropagation(); return false;">';
    }, $html);
}, PHP_INT_MAX);
