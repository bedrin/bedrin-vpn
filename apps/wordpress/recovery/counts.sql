-- SELECT only: safe on the source and repeatable on a disposable restore.
USE wordpress;
SELECT 'wp_commentmeta' AS table_name, COUNT(*) AS records FROM wp_commentmeta
UNION ALL SELECT 'wp_comments', COUNT(*) FROM wp_comments
UNION ALL SELECT 'wp_links', COUNT(*) FROM wp_links
UNION ALL SELECT 'wp_options', COUNT(*) FROM wp_options
UNION ALL SELECT 'wp_postmeta', COUNT(*) FROM wp_postmeta
UNION ALL SELECT 'wp_posts', COUNT(*) FROM wp_posts
UNION ALL SELECT 'wp_term_relationships', COUNT(*) FROM wp_term_relationships
UNION ALL SELECT 'wp_term_taxonomy', COUNT(*) FROM wp_term_taxonomy
UNION ALL SELECT 'wp_termmeta', COUNT(*) FROM wp_termmeta
UNION ALL SELECT 'wp_terms', COUNT(*) FROM wp_terms
UNION ALL SELECT 'wp_usermeta', COUNT(*) FROM wp_usermeta
UNION ALL SELECT 'wp_users', COUNT(*) FROM wp_users
ORDER BY BINARY table_name;
SELECT post_type, post_status, COUNT(*) AS records
FROM wp_posts GROUP BY post_type, post_status ORDER BY post_type, post_status;
SELECT TABLE_NAME, ENGINE, TABLE_COLLATION
FROM information_schema.TABLES WHERE TABLE_SCHEMA = 'wordpress'
ORDER BY BINARY TABLE_NAME;
