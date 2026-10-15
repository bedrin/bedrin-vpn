<?php
/** Plugin Name: Bedrin Resend configuration */
defined('ABSPATH') || exit;

// The official plugin exposes this filter; never save the key in wp_options.
add_filter('resend_get_api_key', function () {
    return defined('BEDRIN_RESEND_ENABLED') && BEDRIN_RESEND_ENABLED
        ? trim(file_get_contents('/run/secrets/resend_api_key')) : '';
});
add_filter('pre_update_option_resend_api_key', '__return_false');
add_filter('pre_option_resend_from_address', function () { return 'wordpress@zmirnofa.me'; });
add_filter('pre_option_resend_from_name', function () { return 'WordPress'; });
add_filter('wp_mail_from', function () { return 'wordpress@zmirnofa.me'; }, PHP_INT_MAX);
add_filter('wp_mail_from_name', function () { return 'WordPress'; }, PHP_INT_MAX);

// Fail closed even if Resend is active in an imported database. Staging sends
// require an explicit CLI invocation and exactly the configured owned mailbox.
add_filter('pre_wp_mail', function ($pre, $atts) {
    if (!defined('BEDRIN_RESEND_ENABLED') || !BEDRIN_RESEND_ENABLED) {
        return false;
    }
    if (!defined('BEDRIN_STAGING') || BEDRIN_STAGING) {
        $to = is_array($atts['to']) ? $atts['to'] : explode(',', $atts['to']);
        $headers = is_array($atts['headers']) ? implode("\n", $atts['headers']) : $atts['headers'];
        if (!defined('WP_CLI') || !WP_CLI ||
            !defined('BEDRIN_STAGING_MAIL_TEST') || BEDRIN_STAGING_MAIL_TEST !== true ||
            !defined('BEDRIN_RESEND_TEST_RECIPIENT') || !is_email(BEDRIN_RESEND_TEST_RECIPIENT) ||
            count($to) !== 1 || trim($to[0]) !== BEDRIN_RESEND_TEST_RECIPIENT ||
            preg_match('/^\s*(?:cc|bcc)\s*:/im', $headers)) {
            return false;
        }
    }
    return $pre;
}, PHP_INT_MAX, 2);

// Never forward the bearer key through a redirect, even to another HTTPS host.
add_filter('http_request_args', function ($args, $url) {
    if ($url === 'https://api.resend.com/emails') {
        $args['redirection'] = 0;
    }
    return $args;
}, PHP_INT_MAX, 2);
