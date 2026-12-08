-- Demo data made by scripts/demo_seed.py on origin/main at 86a606b (schema before migration 0020).
-- Regenerate: git archive <old main> | tar -x -C /tmp/old; HUHQ_DATA_DIR=/tmp/seed HUHQ_ENABLE_FAKE=1 python
-- /tmp/old/scripts/demo_seed.py; sqlite3 /tmp/seed/huhqueue.db .dump (channel tokens replaced by a placeholder).
-- Used by tests/test_db_schema.py to upgrade an old database and check that every row survives.
BEGIN TRANSACTION;
CREATE TABLE api_tokens (
	id VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	token_hash VARCHAR NOT NULL, 
	prefix VARCHAR NOT NULL, 
	scopes JSON NOT NULL, 
	tools JSON NOT NULL, 
	require_approval BOOLEAN NOT NULL, 
	rate_per_min INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	last_used_at DATETIME, "expires_at" DATETIME, "allowed_origins" JSON, "user_id" VARCHAR, "max_public_per_day" INTEGER DEFAULT 0, "max_actions_per_day" INTEGER DEFAULT 0, "allowed_channel_ids" JSON, "auto_confirm" BOOLEAN DEFAULT 0, 
	PRIMARY KEY (id), 
	UNIQUE (token_hash)
);
CREATE TABLE audit_log (
	id INTEGER NOT NULL, 
	at DATETIME NOT NULL, 
	actor VARCHAR NOT NULL, 
	token_id VARCHAR, 
	tool VARCHAR NOT NULL, 
	method VARCHAR NOT NULL, 
	path VARCHAR NOT NULL, 
	status INTEGER NOT NULL, 
	detail TEXT NOT NULL, "action" VARCHAR DEFAULT '', "risk" VARCHAR DEFAULT '', "input_hash" VARCHAR DEFAULT '', "created_ids" JSON, "result" VARCHAR DEFAULT '', 
	PRIMARY KEY (id)
);
CREATE TABLE automations (
	id VARCHAR NOT NULL, 
	kind VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	channel_ids JSON NOT NULL, 
	config JSON NOT NULL, 
	state JSON NOT NULL, 
	active BOOLEAN NOT NULL, 
	next_run_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE bio_pages (
	id VARCHAR NOT NULL, 
	slug VARCHAR NOT NULL, 
	title VARCHAR NOT NULL, 
	bio TEXT NOT NULL, 
	avatar_url TEXT NOT NULL, 
	theme JSON NOT NULL, 
	blocks JSON NOT NULL, 
	published BOOLEAN NOT NULL, 
	views INTEGER NOT NULL, 
	daily_views JSON NOT NULL, 
	domain VARCHAR NOT NULL, 
	settings JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
);
CREATE TABLE bio_subscribers (
	id VARCHAR NOT NULL, 
	page_id VARCHAR NOT NULL, 
	block_id VARCHAR NOT NULL, 
	email VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	referrer VARCHAR NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE campaigns (
	id VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	color VARCHAR NOT NULL, 
	description TEXT NOT NULL, 
	start_date VARCHAR NOT NULL, 
	end_date VARCHAR NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);
CREATE TABLE channel_groups (
	id VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	channel_ids JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE channels (
	id VARCHAR NOT NULL, 
	provider VARCHAR NOT NULL, 
	external_id VARCHAR NOT NULL, 
	username VARCHAR NOT NULL, 
	display_name VARCHAR NOT NULL, 
	avatar_url TEXT NOT NULL, 
	access_token_enc TEXT, 
	refresh_token_enc TEXT, 
	token_expires_at DATETIME, 
	refresh_expires_at DATETIME, 
	token_obtained_at DATETIME, 
	scopes TEXT NOT NULL, 
	status VARCHAR NOT NULL, 
	status_detail TEXT NOT NULL, 
	timezone VARCHAR NOT NULL, 
	daily_limit INTEGER NOT NULL, 
	paused BOOLEAN NOT NULL, 
	meta JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, "rate_limited_until" DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_channel_provider_ext UNIQUE (provider, external_id)
);
INSERT INTO "channels" VALUES('ch_1447f19dbd7c','instagram','demo-instagram','huhbyte.ai','HuhByte AI','/files/md_462a5ba85e66','fixture-not-a-token',NULL,'2027-02-01 02:01:38.212015',NULL,'2026-12-08 02:01:38.266882','','active','','Europe/Dublin',2,0,'{"followers_count": 12840, "media_count": 214, "account_type": "BUSINESS", "profile_synced_at": "2026-12-08T02:01:38.212015"}','2026-12-08 02:01:38.267951','2026-12-08 02:01:38.267956',NULL);
INSERT INTO "channels" VALUES('ch_66ad82c97226','tiktok','demo-tiktok','huhbyte','HuhByte','/files/md_7638ae0a7a08','fixture-not-a-token',NULL,'2027-02-01 02:01:38.212015',NULL,'2026-12-08 02:01:38.309718','','active','','Europe/Dublin',2,0,'{"followers_count": 30410, "media_count": 166, "account_type": "TikTok creator", "profile_synced_at": "2026-12-08T02:01:38.212015"}','2026-12-08 02:01:38.310111','2026-12-08 02:01:38.310114',NULL);
INSERT INTO "channels" VALUES('ch_1146fcf17ed6','youtube','demo-youtube','huhbyte','HuhByte AI','/files/md_12fb853747c4','fixture-not-a-token',NULL,'2027-02-01 02:01:38.212015',NULL,'2026-12-08 02:01:38.328020','','active','','Europe/Dublin',2,0,'{"followers_count": 5120, "media_count": 88, "account_type": "YouTube channel", "profile_synced_at": "2026-12-08T02:01:38.212015"}','2026-12-08 02:01:38.328292','2026-12-08 02:01:38.328295',NULL);
CREATE TABLE comments (
	id VARCHAR NOT NULL, 
	channel_id VARCHAR NOT NULL, 
	external_id VARCHAR NOT NULL, 
	parent_external_id VARCHAR, 
	media_external_id VARCHAR NOT NULL, 
	media_permalink TEXT NOT NULL, 
	media_caption TEXT NOT NULL, 
	author VARCHAR NOT NULL, 
	text TEXT NOT NULL, 
	at DATETIME, 
	like_count INTEGER NOT NULL, 
	is_own BOOLEAN NOT NULL, 
	status VARCHAR NOT NULL, 
	flagged BOOLEAN NOT NULL, 
	assignee VARCHAR NOT NULL, 
	synced_at DATETIME NOT NULL, "kind" VARCHAR DEFAULT 'comment', 
	PRIMARY KEY (id), 
	CONSTRAINT uq_comment_ext UNIQUE (channel_id, external_id), 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE CASCADE
);
INSERT INTO "comments" VALUES('cm_ef484128c644','ch_1447f19dbd7c','dc0',NULL,'demo0','https://example.invalid/demo','Claude 5 benchmarks, explained in 30s','ai_fan','Which model is the fastest right now?','2026-12-08 01:01:38.212015',0,0,'open',0,'','2026-12-08 02:01:49.767426','comment');
INSERT INTO "comments" VALUES('cm_eb8fdd709076','ch_1447f19dbd7c','dc1',NULL,'demo0','https://example.invalid/demo','Claude 5 benchmarks, explained in 30s','dev.daily','Saved! Great breakdown 🙌','2026-12-08 00:01:38.212015',1,0,'open',0,'','2026-12-08 02:01:49.767436','comment');
INSERT INTO "comments" VALUES('cm_5ca7b243eb27','ch_1447f19dbd7c','dc2',NULL,'demo0','https://example.invalid/demo','Claude 5 benchmarks, explained in 30s','mlnerd','Source for the benchmark?','2026-12-07 23:01:38.212015',2,0,'open',0,'','2026-12-08 02:01:49.767438','comment');
INSERT INTO "comments" VALUES('cm_b16c32171ecb','ch_1146fcf17ed6','dy1',NULL,'demo3','','Why small models are winning','Priya K','More videos like this please!','2026-12-07 21:01:38.212015',0,0,'open',0,'','2026-12-08 02:01:49.768300','comment');
CREATE TABLE contacts (
	id VARCHAR NOT NULL, 
	handle VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	notes TEXT NOT NULL, 
	tags JSON NOT NULL, 
	assignee VARCHAR NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (handle)
);
CREATE TABLE events (
	id INTEGER NOT NULL, 
	at DATETIME NOT NULL, 
	level VARCHAR NOT NULL, 
	kind VARCHAR NOT NULL, 
	message TEXT NOT NULL, 
	target_id VARCHAR, 
	channel_id VARCHAR, 
	notify BOOLEAN NOT NULL, 
	read BOOLEAN NOT NULL, "user_id" VARCHAR, 
	PRIMARY KEY (id)
);
INSERT INTO "events" VALUES(1,'2026-12-08 02:01:49.446461','info','log','Created (queue) for huhbyte.ai','pt_d0f9b93da8ed','ch_1447f19dbd7c',0,0,NULL);
INSERT INTO "events" VALUES(2,'2026-12-08 02:01:49.446470','info','log','Created (queue) for huhbyte','pt_10f414c28104','ch_66ad82c97226',0,0,NULL);
INSERT INTO "events" VALUES(3,'2026-12-08 02:01:49.520492','info','log','Created (queue) for huhbyte.ai','pt_fb20818e1476','ch_1447f19dbd7c',0,0,NULL);
INSERT INTO "events" VALUES(4,'2026-12-08 02:01:49.646633','info','log','Created (queue) for huhbyte.ai','pt_e0a8da78e765','ch_1447f19dbd7c',0,0,NULL);
INSERT INTO "events" VALUES(5,'2026-12-08 02:01:49.646639','info','log','Created (queue) for huhbyte','pt_5f80787631ea','ch_1146fcf17ed6',0,0,NULL);
INSERT INTO "events" VALUES(6,'2026-12-08 02:01:49.706218','info','log','Created (queue) for huhbyte','pt_89a0e8799874','ch_66ad82c97226',0,0,NULL);
INSERT INTO "events" VALUES(7,'2026-12-08 02:01:49.745920','info','log','Created (draft) for huhbyte.ai','pt_ef6d8b3f0abe','ch_1447f19dbd7c',0,0,NULL);
CREATE TABLE follower_snapshots (
	id INTEGER NOT NULL, 
	channel_id VARCHAR NOT NULL, 
	day VARCHAR NOT NULL, 
	followers INTEGER, 
	media_count INTEGER, 
	source VARCHAR NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_follower_snapshot_day UNIQUE (channel_id, day), 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE CASCADE
);
CREATE TABLE ideas (
	id VARCHAR NOT NULL, 
	title VARCHAR NOT NULL, 
	body TEXT NOT NULL, 
	"column" VARCHAR NOT NULL, 
	tags JSON NOT NULL, 
	media_ids JSON NOT NULL, 
	position INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "ideas" VALUES('id_7a60a8c21bd4','Explain Mixture-of-Experts in 30s','','todo','[]','[]',0,'2026-12-08 02:01:49.770052','2026-12-08 02:01:49.770059');
INSERT INTO "ideas" VALUES('id_cf3e465f8c27','YC Demo Day recap carousel','','in_progress','[]','[]',0,'2026-12-08 02:01:49.770061','2026-12-08 02:01:49.770063');
INSERT INTO "ideas" VALUES('id_508232f4484e','AI fact series #12','','unassigned','["fact"]','[]',0,'2026-12-08 02:01:49.770065','2026-12-08 02:01:49.770066');
INSERT INTO "ideas" VALUES('id_edb59a3a79e4','Cursor vs Windsurf','','done','[]','[]',0,'2026-12-08 02:01:49.770069','2026-12-08 02:01:49.770070');
CREATE TABLE link_clicks (
	id INTEGER NOT NULL, 
	link_id VARCHAR NOT NULL, 
	at DATETIME NOT NULL, 
	referrer VARCHAR NOT NULL, 
	ua_hash VARCHAR NOT NULL, 
	device VARCHAR NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE links (
	id VARCHAR NOT NULL, 
	code VARCHAR NOT NULL, 
	url TEXT NOT NULL, 
	campaign VARCHAR NOT NULL, 
	post_id VARCHAR NOT NULL, 
	clicks INTEGER NOT NULL, 
	title VARCHAR NOT NULL, 
	source VARCHAR NOT NULL, 
	target_id VARCHAR NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);
CREATE TABLE media (
	id VARCHAR NOT NULL, 
	filename VARCHAR NOT NULL, 
	stored_name VARCHAR NOT NULL, 
	public_token VARCHAR NOT NULL, 
	mime VARCHAR NOT NULL, 
	kind VARCHAR NOT NULL, 
	size INTEGER NOT NULL, 
	width INTEGER, 
	height INTEGER, 
	jpeg_name VARCHAR, 
	alt_text TEXT NOT NULL, 
	endcard_name VARCHAR, 
	sha256 VARCHAR NOT NULL, 
	duration FLOAT, 
	created_at DATETIME NOT NULL, "title" VARCHAR DEFAULT '', "tags" JSON, "folder" VARCHAR DEFAULT '', "phash" VARCHAR DEFAULT '', "deleted_at" DATETIME, 
	PRIMARY KEY (id)
);
INSERT INTO "media" VALUES('md_462a5ba85e66','avatar-H.png','md_462a5ba85e66-avatar-H.png','tfeEoQbfZLPMAMecGL3NlM-M6nLqW_yq','image/png','image',687,200,200,'md_462a5ba85e66-avatar-H.jpg','',NULL,'d2619bc390da8f2f22e92536b8d65e1ac5fa0a92fa18d175df60458e2a1a7ef0',NULL,'2026-12-08 02:01:38.265050','','[]','','',NULL);
INSERT INTO "media" VALUES('md_7638ae0a7a08','avatar-H.png','md_7638ae0a7a08-avatar-H.png','gW6o24UAxjCKG5Q6k1iq3kgEXaXGI_At','image/png','image',687,200,200,'md_7638ae0a7a08-avatar-H.jpg','',NULL,'c250510c7eda0f720f8f2311a69bdb3e4c6c93abcf4bbf2d247955803c774b3f',NULL,'2026-12-08 02:01:38.306142','','[]','','',NULL);
INSERT INTO "media" VALUES('md_12fb853747c4','avatar-Y.png','md_12fb853747c4-avatar-Y.png','VTlyEdqwWAXola4N-fVZOFjNPfpShMKG','image/png','image',2219,200,200,'md_12fb853747c4-avatar-Y.jpg','',NULL,'ee7f2c4c5c32f001e349699679e24ace0b225e3d8985ad5b61743ef790955b13',NULL,'2026-12-08 02:01:38.327489','','[]','','',NULL);
INSERT INTO "media" VALUES('md_8e595c95329a','post0.png','md_8e595c95329a-post0.png','6YGMO_eNmbjHXOwu4Lrg80NIhkk9gF1Q','image/png','image',32999,1080,1350,'md_8e595c95329a-post0.jpg','',NULL,'d32f6f26189ccd4b672711bbced8172da0c5e6c7f4cfd632f46ac0b1a00e36ca',NULL,'2026-12-08 02:01:38.563026','','[]','','',NULL);
INSERT INTO "media" VALUES('md_43453a4e0e4c','post1.png','md_43453a4e0e4c-post1.png','2RMTK1Dt3C12js-brn2qhYruUqLyDFCV','image/png','image',36580,1080,1350,'md_43453a4e0e4c-post1.jpg','',NULL,'83573f9073b064751ac09d3d043196b75f74c7d795383606677ef46d0486862b',NULL,'2026-12-08 02:01:38.772775','','[]','','',NULL);
INSERT INTO "media" VALUES('md_b2133d7f9bcf','post2.png','md_b2133d7f9bcf-post2.png','I8B02YFUQXxX-0gSL5YL7rnZIkE90iqf','image/png','image',30289,1080,1350,'md_b2133d7f9bcf-post2.jpg','',NULL,'aa16a0b698289eb566e8bb20209bd55c12aea2ef7f03a183f375643b723f928b',NULL,'2026-12-08 02:01:38.987250','','[]','','',NULL);
INSERT INTO "media" VALUES('md_87278caa23c2','post3.png','md_87278caa23c2-post3.png','NHQkhfVpip0zGR8pq0kaZosPPaKHFnjN','image/png','image',34252,1080,1350,'md_87278caa23c2-post3.jpg','',NULL,'4ebcb40fa0de374894e2f61082b46f1da43cd9c7825cfb686a768ce251a6942b',NULL,'2026-12-08 02:01:39.228812','','[]','','',NULL);
INSERT INTO "media" VALUES('md_e87af3e186fd','post4.png','md_e87af3e186fd-post4.png','gtcvLYVCEjHRoelEFy3lA9nL5NlM92Mv','image/png','image',37359,1080,1350,'md_e87af3e186fd-post4.jpg','',NULL,'ef117e2659ec350cf7996395904d118b054c4bf6241be46f8dd04bac1c82d582',NULL,'2026-12-08 02:01:39.511932','','[]','','',NULL);
INSERT INTO "media" VALUES('md_fe06597cc72a','clip0.mp4','md_fe06597cc72a-clip0.mp4','C4m-XvEqZGWmjMoTm9nKN5rbQ1xPp8A3','video/mp4','video',25777,720,1280,NULL,'',NULL,'436f680d6eb0cda0c84662ec9581545f6c2318ef73995a1f3ed97e4fb3b44f51',3.0,'2026-12-08 02:01:42.953481','','[]','','',NULL);
INSERT INTO "media" VALUES('md_3cd8b73944ab','clip2.mp4','md_3cd8b73944ab-clip2.mp4','V_WfFeMo7DHa8aRAEccI-gUET7jWuGxg','video/mp4','video',25135,720,1280,NULL,'',NULL,'10d98e58b07969c59a9eb1d116410283f525ea38e75b93f16f9ca8c2874b1efe',3.0,'2026-12-08 02:01:46.055333','','[]','','',NULL);
INSERT INTO "media" VALUES('md_2362e64153f6','clip3.mp4','md_2362e64153f6-clip3.mp4','1V-gvGbAKyko_Xr-GSdD95wPPYAzwN80','video/mp4','video',26023,720,1280,NULL,'',NULL,'962138b5c9e86cda073a59a66022624594512c9a59596e370f3077cdaff91e46',3.0,'2026-12-08 02:01:49.274351','','[]','','',NULL);
CREATE TABLE oauth_states (
	state VARCHAR NOT NULL, 
	provider VARCHAR NOT NULL, 
	code_verifier VARCHAR NOT NULL, 
	redirect_uri TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (state)
);
CREATE TABLE post_notes (
	id VARCHAR NOT NULL, 
	post_id VARCHAR NOT NULL, 
	author VARCHAR NOT NULL, 
	author_id VARCHAR, 
	text TEXT NOT NULL, 
	mentions JSON NOT NULL, 
	at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE post_targets (
	id VARCHAR NOT NULL, 
	post_id VARCHAR NOT NULL, 
	channel_id VARCHAR NOT NULL, 
	caption_override TEXT, 
	media_override JSON, 
	options JSON NOT NULL, 
	schedule_mode VARCHAR NOT NULL, 
	prioritized BOOLEAN NOT NULL, 
	scheduled_at DATETIME, 
	status VARCHAR NOT NULL, 
	override_rate_limit BOOLEAN NOT NULL, 
	attempts INTEGER NOT NULL, 
	next_attempt_at DATETIME, 
	last_error TEXT NOT NULL, 
	provider_state JSON NOT NULL, 
	external_id VARCHAR NOT NULL, 
	permalink TEXT NOT NULL, 
	published_at DATETIME, 
	insights JSON NOT NULL, 
	insights_at DATETIME, 
	locked_at DATETIME, 
	approval JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(post_id) REFERENCES posts (id) ON DELETE CASCADE, 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE CASCADE
);
INSERT INTO "post_targets" VALUES('pt_d0f9b93da8ed','po_e259f9dae2ae','ch_1447f19dbd7c',NULL,'null','{"follow_cta": "comment", "ig_type": "auto", "posting_method": "auto", "first_comment": "", "collaborators": "", "share_to_feed": true, "cover_url": "", "thumb_offset": null, "location_id": "", "is_ai_generated": false}','queue',0,'2026-12-08 09:30:00.000000','scheduled',0,0,NULL,'','{}','','',NULL,'{}',NULL,NULL,'{}','2026-12-08 02:01:49.358899','2026-12-08 02:01:49.382698');
INSERT INTO "post_targets" VALUES('pt_10f414c28104','po_e259f9dae2ae','ch_66ad82c97226',NULL,'["md_fe06597cc72a"]','{"follow_cta": "comment", "tt_mode": "inbox", "privacy_level": "", "title": "", "disable_comment": false, "disable_duet": false, "disable_stitch": false, "video_cover_timestamp_ms": null, "brand_organic_toggle": false, "brand_content_toggle": false, "is_aigc": false, "auto_add_music": true, "video_source": "upload"}','queue',0,'2026-12-08 09:30:00.000000','scheduled',0,0,NULL,'','{}','','',NULL,'{}',NULL,NULL,'{}','2026-12-08 02:01:49.397945','2026-12-08 02:01:49.416709');
INSERT INTO "post_targets" VALUES('pt_fb20818e1476','po_c1c2c05219ee','ch_1447f19dbd7c',NULL,'null','{"follow_cta": "comment", "ig_type": "auto", "posting_method": "auto", "first_comment": "", "collaborators": "", "share_to_feed": true, "cover_url": "", "thumb_offset": null, "location_id": "", "is_ai_generated": false}','queue',0,'2026-12-08 18:30:00.000000','scheduled',0,0,NULL,'','{}','','',NULL,'{}',NULL,NULL,'{}','2026-12-08 02:01:49.495197','2026-12-08 02:01:49.519233');
INSERT INTO "post_targets" VALUES('pt_e0a8da78e765','po_03261cd756be','ch_1447f19dbd7c',NULL,'null','{"follow_cta": "comment", "ig_type": "auto", "posting_method": "auto", "first_comment": "", "collaborators": "", "share_to_feed": true, "cover_url": "", "thumb_offset": null, "location_id": "", "is_ai_generated": false}','queue',0,'2026-12-09 09:30:00.000000','scheduled',0,0,NULL,'','{}','','',NULL,'{}',NULL,NULL,'{}','2026-12-08 02:01:49.592247','2026-12-08 02:01:49.616954');
INSERT INTO "post_targets" VALUES('pt_5f80787631ea','po_03261cd756be','ch_1146fcf17ed6',NULL,'["md_3cd8b73944ab"]','{"follow_cta": "comment", "yt_format": "short", "yt_title": "Gemini now runs fully on-device. Why that matters for privacy \ud83d\udd10 #AI #Google", "yt_category": "28", "yt_privacy": "public", "yt_license": "youtube", "yt_notify_subscribers": true, "yt_embeddable": true, "yt_made_for_kids": false, "yt_synthetic_media": false, "yt_tags": "", "yt_thumbnail_media_id": "", "yt_playlist_id": "", "yt_publish_at": "", "yt_captions_text": "", "yt_captions_language": "en", "first_comment": "", "posting_method": "auto"}','queue',0,'2026-12-08 09:30:00.000000','scheduled',0,0,NULL,'','{}','','',NULL,'{}',NULL,NULL,'{}','2026-12-08 02:01:49.619519','2026-12-08 02:01:49.645686');
INSERT INTO "post_targets" VALUES('pt_89a0e8799874','po_b8beb93aa8b0','ch_66ad82c97226',NULL,'["md_2362e64153f6"]','{"follow_cta": "comment", "tt_mode": "inbox", "privacy_level": "", "title": "", "disable_comment": false, "disable_duet": false, "disable_stitch": false, "video_cover_timestamp_ms": null, "brand_organic_toggle": false, "brand_content_toggle": false, "is_aigc": false, "auto_add_music": true, "video_source": "upload"}','queue',0,'2026-12-08 18:30:00.000000','scheduled',0,0,NULL,'','{}','','',NULL,'{}',NULL,NULL,'{}','2026-12-08 02:01:49.680078','2026-12-08 02:01:49.691453');
INSERT INTO "post_targets" VALUES('pt_ef6d8b3f0abe','po_02b67cb9124e','ch_1447f19dbd7c',NULL,'null','{"follow_cta": "comment", "ig_type": "auto", "posting_method": "auto", "first_comment": "", "collaborators": "", "share_to_feed": true, "cover_url": "", "thumb_offset": null, "location_id": "", "is_ai_generated": false}','draft',0,NULL,'draft',0,0,NULL,'','{}','','',NULL,'{}',NULL,NULL,'{}','2026-12-08 02:01:49.735937','2026-12-08 02:01:49.744876');
INSERT INTO "post_targets" VALUES('pt_9bd0be1ce02f','po_77f0946ec6e3','ch_1447f19dbd7c',NULL,NULL,'{}','queue',0,'2026-12-07 02:01:38.212015','sent',0,0,NULL,'','{}','demo0','https://example.invalid/demo','2026-12-07 02:01:38.212015','{"views": 18200, "reach": 12100, "likes": 940, "comments": 61, "shares": 120, "saved": 210, "engagement_rate": 9.26}','2026-12-08 02:01:38.212015',NULL,'{}','2026-12-08 02:01:49.778398','2026-12-08 02:01:49.778402');
INSERT INTO "post_targets" VALUES('pt_e0147ee546eb','po_abbff513cb72','ch_66ad82c97226',NULL,NULL,'{}','queue',0,'2026-12-06 02:01:38.212015','sent',0,0,NULL,'','{}','demo1','https://example.invalid/demo','2026-12-06 02:01:38.212015','{"views": 41200, "likes": 3100, "comments": 140, "shares": 380, "engagement_rate": 8.79}','2026-12-08 02:01:38.212015',NULL,'{}','2026-12-08 02:01:49.778405','2026-12-08 02:01:49.778406');
INSERT INTO "post_targets" VALUES('pt_4d395e2975d8','po_74eef0416d38','ch_1447f19dbd7c',NULL,NULL,'{}','queue',0,'2026-12-05 02:01:38.212015','sent',0,0,NULL,'','{}','demo2','https://example.invalid/demo','2026-12-05 02:01:38.212015','{"views": 9100, "reach": 7300, "likes": 512, "comments": 22, "shares": 40, "saved": 95, "engagement_rate": 7.86}','2026-12-08 02:01:38.212015',NULL,'{}','2026-12-08 02:01:49.778409','2026-12-08 02:01:49.778410');
INSERT INTO "post_targets" VALUES('pt_6862944ccbe3','po_94f1a362b0bf','ch_1146fcf17ed6',NULL,NULL,'{}','queue',0,'2026-12-04 02:01:38.212015','sent',0,0,NULL,'','{}','demo3','https://example.invalid/demo','2026-12-04 02:01:38.212015','{"views": 6400, "likes": 410, "comments": 33, "engagement_rate": 6.92}','2026-12-08 02:01:38.212015',NULL,'{}','2026-12-08 02:01:49.778412','2026-12-08 02:01:49.778413');
INSERT INTO "post_targets" VALUES('pt_e344fd58bbf2','po_dc711f4fd495','ch_1447f19dbd7c',NULL,NULL,'{}','custom',0,'2026-12-07 23:01:38.212015','failed',0,4,NULL,'Instagram could not download the media. Make sure the public media URL / tunnel is running.','{}','','',NULL,'{}',NULL,NULL,'{}','2026-12-08 02:01:49.779183','2026-12-08 02:01:49.779187');
CREATE TABLE posts (
	id VARCHAR NOT NULL, 
	caption TEXT NOT NULL, 
	media_ids JSON NOT NULL, 
	tags JSON NOT NULL, 
	note TEXT NOT NULL, 
	topic_key VARCHAR NOT NULL, 
	campaign VARCHAR NOT NULL, 
	source VARCHAR NOT NULL, 
	idea_id VARCHAR, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "posts" VALUES('po_e259f9dae2ae','🚀 GPT-6 preview just dropped - here''s what actually changed for builders.

#AI #OpenAI #TechNews','["md_8e595c95329a"]','["news"]','','','','ui',NULL,'2026-12-08 02:01:49.307762','2026-12-08 02:01:49.307772');
INSERT INTO "posts" VALUES('po_c1c2c05219ee','🟧 YC W27: five AI startups worth watching this batch. Swipe →

#YC #AIstartups','["md_43453a4e0e4c", "md_87278caa23c2"]','["news"]','','','','ui',NULL,'2026-12-08 02:01:49.468147','2026-12-08 02:01:49.468159');
INSERT INTO "posts" VALUES('po_03261cd756be','Gemini now runs fully on-device. Why that matters for privacy 🔐 #AI #Google','["md_b2133d7f9bcf"]','["news"]','','','','ui',NULL,'2026-12-08 02:01:49.555667','2026-12-08 02:01:49.555678');
INSERT INTO "posts" VALUES('po_b8beb93aa8b0','🤯 AI fact: a token is not a word. Here''s the 15-second explanation.','["md_87278caa23c2"]','["news"]','','','','ui',NULL,'2026-12-08 02:01:49.666593','2026-12-08 02:01:49.666602');
INSERT INTO "posts" VALUES('po_02b67cb9124e','Draft: weekly roundup - top 7 AI launches','["md_e87af3e186fd"]','[]','','','','ui',NULL,'2026-12-08 02:01:49.707972','2026-12-08 02:01:49.707979');
INSERT INTO "posts" VALUES('po_77f0946ec6e3','Claude 5 benchmarks, explained in 30s #AI','["md_8e595c95329a"]','["news"]','','','','ui',NULL,'2026-12-08 02:01:49.774712','2026-12-08 02:01:49.774721');
INSERT INTO "posts" VALUES('po_abbff513cb72','This AI makes 3D from one photo 🤯','["md_43453a4e0e4c"]','["news"]','','','','ui',NULL,'2026-12-08 02:01:49.774724','2026-12-08 02:01:49.774725');
INSERT INTO "posts" VALUES('po_74eef0416d38','OpenAI DevDay in 60 seconds','["md_b2133d7f9bcf"]','["news"]','','','','ui',NULL,'2026-12-08 02:01:49.774728','2026-12-08 02:01:49.774729');
INSERT INTO "posts" VALUES('po_94f1a362b0bf','Why small models are winning','["md_87278caa23c2"]','["news"]','','','','ui',NULL,'2026-12-08 02:01:49.774731','2026-12-08 02:01:49.774732');
INSERT INTO "posts" VALUES('po_dc711f4fd495','FAIL demo: media URL unreachable','["md_e87af3e186fd"]','[]','','','','ui',NULL,'2026-12-08 02:01:49.777223','2026-12-08 02:01:49.777230');
CREATE TABLE publish_attempts (
	id INTEGER NOT NULL, 
	target_id VARCHAR NOT NULL, 
	channel_id VARCHAR NOT NULL, 
	attempt INTEGER NOT NULL, 
	started_at DATETIME NOT NULL, 
	finished_at DATETIME, 
	outcome VARCHAR NOT NULL, 
	error_code VARCHAR NOT NULL, 
	error TEXT NOT NULL, 
	retry_after INTEGER, 
	http_status INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(target_id) REFERENCES post_targets (id) ON DELETE CASCADE
);
CREATE TABLE revisions (
	id INTEGER NOT NULL, 
	post_id VARCHAR NOT NULL, 
	rev INTEGER NOT NULL, 
	at DATETIME NOT NULL, 
	actor VARCHAR NOT NULL, 
	snapshot JSON NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT);
INSERT INTO "schema_migrations" VALUES(1,'baseline','2026-12-08T02:01:37+00:00');
INSERT INTO "schema_migrations" VALUES(10,'teams_bootstrap_owner','2026-12-08T02:01:37+00:00');
CREATE TABLE settings (
	"key" VARCHAR NOT NULL, 
	value JSON NOT NULL, 
	PRIMARY KEY ("key")
);
CREATE TABLE slots (
	id INTEGER NOT NULL, 
	channel_id VARCHAR NOT NULL, 
	weekday INTEGER NOT NULL, 
	time VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE CASCADE
);
INSERT INTO "slots" VALUES(1,'ch_1447f19dbd7c',0,'09:30');
INSERT INTO "slots" VALUES(2,'ch_1447f19dbd7c',0,'18:30');
INSERT INTO "slots" VALUES(3,'ch_1447f19dbd7c',1,'09:30');
INSERT INTO "slots" VALUES(4,'ch_1447f19dbd7c',1,'18:30');
INSERT INTO "slots" VALUES(5,'ch_1447f19dbd7c',2,'09:30');
INSERT INTO "slots" VALUES(6,'ch_1447f19dbd7c',2,'18:30');
INSERT INTO "slots" VALUES(7,'ch_1447f19dbd7c',3,'09:30');
INSERT INTO "slots" VALUES(8,'ch_1447f19dbd7c',3,'18:30');
INSERT INTO "slots" VALUES(9,'ch_1447f19dbd7c',4,'09:30');
INSERT INTO "slots" VALUES(10,'ch_1447f19dbd7c',4,'18:30');
INSERT INTO "slots" VALUES(11,'ch_1447f19dbd7c',5,'09:30');
INSERT INTO "slots" VALUES(12,'ch_1447f19dbd7c',5,'18:30');
INSERT INTO "slots" VALUES(13,'ch_1447f19dbd7c',6,'09:30');
INSERT INTO "slots" VALUES(14,'ch_1447f19dbd7c',6,'18:30');
INSERT INTO "slots" VALUES(15,'ch_66ad82c97226',0,'09:30');
INSERT INTO "slots" VALUES(16,'ch_66ad82c97226',0,'18:30');
INSERT INTO "slots" VALUES(17,'ch_66ad82c97226',1,'09:30');
INSERT INTO "slots" VALUES(18,'ch_66ad82c97226',1,'18:30');
INSERT INTO "slots" VALUES(19,'ch_66ad82c97226',2,'09:30');
INSERT INTO "slots" VALUES(20,'ch_66ad82c97226',2,'18:30');
INSERT INTO "slots" VALUES(21,'ch_66ad82c97226',3,'09:30');
INSERT INTO "slots" VALUES(22,'ch_66ad82c97226',3,'18:30');
INSERT INTO "slots" VALUES(23,'ch_66ad82c97226',4,'09:30');
INSERT INTO "slots" VALUES(24,'ch_66ad82c97226',4,'18:30');
INSERT INTO "slots" VALUES(25,'ch_66ad82c97226',5,'09:30');
INSERT INTO "slots" VALUES(26,'ch_66ad82c97226',5,'18:30');
INSERT INTO "slots" VALUES(27,'ch_66ad82c97226',6,'09:30');
INSERT INTO "slots" VALUES(28,'ch_66ad82c97226',6,'18:30');
INSERT INTO "slots" VALUES(29,'ch_1146fcf17ed6',0,'09:30');
INSERT INTO "slots" VALUES(30,'ch_1146fcf17ed6',0,'18:30');
INSERT INTO "slots" VALUES(31,'ch_1146fcf17ed6',1,'09:30');
INSERT INTO "slots" VALUES(32,'ch_1146fcf17ed6',1,'18:30');
INSERT INTO "slots" VALUES(33,'ch_1146fcf17ed6',2,'09:30');
INSERT INTO "slots" VALUES(34,'ch_1146fcf17ed6',2,'18:30');
INSERT INTO "slots" VALUES(35,'ch_1146fcf17ed6',3,'09:30');
INSERT INTO "slots" VALUES(36,'ch_1146fcf17ed6',3,'18:30');
INSERT INTO "slots" VALUES(37,'ch_1146fcf17ed6',4,'09:30');
INSERT INTO "slots" VALUES(38,'ch_1146fcf17ed6',4,'18:30');
INSERT INTO "slots" VALUES(39,'ch_1146fcf17ed6',5,'09:30');
INSERT INTO "slots" VALUES(40,'ch_1146fcf17ed6',5,'18:30');
INSERT INTO "slots" VALUES(41,'ch_1146fcf17ed6',6,'09:30');
INSERT INTO "slots" VALUES(42,'ch_1146fcf17ed6',6,'18:30');
CREATE TABLE story_snapshots (
	id INTEGER NOT NULL, 
	channel_id VARCHAR NOT NULL, 
	external_id VARCHAR NOT NULL, 
	media_type VARCHAR NOT NULL, 
	media_url TEXT NOT NULL, 
	thumbnail_url TEXT NOT NULL, 
	permalink TEXT NOT NULL, 
	caption TEXT NOT NULL, 
	posted_at DATETIME, 
	metrics JSON NOT NULL, 
	reads INTEGER NOT NULL, 
	last_read_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_story_snapshot UNIQUE (channel_id, external_id), 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE CASCADE
);
CREATE TABLE user_sessions (
	id VARCHAR NOT NULL, 
	user_id VARCHAR NOT NULL, 
	secret_hash VARCHAR NOT NULL, 
	created_at DATETIME NOT NULL, 
	last_seen_at DATETIME NOT NULL, 
	ip VARCHAR NOT NULL, 
	user_agent TEXT NOT NULL, 
	revoked_at DATETIME, 
	PRIMARY KEY (id)
);
CREATE TABLE users (
	id VARCHAR NOT NULL, 
	email VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	role VARCHAR NOT NULL, 
	password_hash VARCHAR NOT NULL, 
	totp_secret_enc TEXT NOT NULL, 
	totp_enabled BOOLEAN NOT NULL, 
	recovery_hashes JSON NOT NULL, 
	invite_token_hash VARCHAR NOT NULL, 
	channel_ids JSON NOT NULL, 
	channel_access JSON NOT NULL, 
	handle VARCHAR NOT NULL, 
	invite_expires_at DATETIME, 
	invited_by VARCHAR NOT NULL, 
	invited_by_id VARCHAR, 
	accepted_at DATETIME, 
	disabled BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	last_login_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (email)
);
CREATE TABLE waitlist_entries (
	id VARCHAR NOT NULL, 
	email_hash VARCHAR NOT NULL, 
	email_enc TEXT NOT NULL, 
	cloud BOOLEAN NOT NULL, 
	studio BOOLEAN NOT NULL, 
	note_enc TEXT, 
	referrer VARCHAR NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE webhook_deliveries (
	id VARCHAR NOT NULL, 
	webhook_id VARCHAR NOT NULL, 
	event VARCHAR NOT NULL, 
	payload JSON NOT NULL, 
	status VARCHAR NOT NULL, 
	attempts INTEGER NOT NULL, 
	next_attempt_at DATETIME, 
	response_code INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
CREATE TABLE webhooks (
	id VARCHAR NOT NULL, 
	url TEXT NOT NULL, 
	secret_enc TEXT NOT NULL, 
	events JSON NOT NULL, 
	active BOOLEAN NOT NULL, 
	failures INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_audit_log_at ON audit_log (at);
CREATE INDEX ix_channels_provider ON channels (provider);
CREATE INDEX ix_events_at ON events (at);
CREATE INDEX ix_events_target_id ON events (target_id);
CREATE INDEX ix_media_sha256 ON media (sha256);
CREATE INDEX ix_posts_campaign ON posts (campaign);
CREATE INDEX ix_posts_topic_key ON posts (topic_key);
CREATE INDEX ix_comments_at ON comments (at);
CREATE INDEX ix_comments_channel_id ON comments (channel_id);
CREATE INDEX ix_post_targets_channel_id ON post_targets (channel_id);
CREATE INDEX ix_post_targets_post_id ON post_targets (post_id);
CREATE INDEX ix_post_targets_scheduled_at ON post_targets (scheduled_at);
CREATE INDEX ix_post_targets_status ON post_targets (status);
CREATE INDEX ix_slots_channel_id ON slots (channel_id);
CREATE INDEX ix_publish_attempts_target_id ON publish_attempts (target_id);
CREATE INDEX ix_follower_snapshots_day ON follower_snapshots (day);
CREATE INDEX ix_follower_snapshots_channel_id ON follower_snapshots (channel_id);
CREATE INDEX ix_story_snapshots_channel_id ON story_snapshots (channel_id);
CREATE INDEX ix_story_snapshots_posted_at ON story_snapshots (posted_at);
CREATE INDEX ix_story_snapshots_external_id ON story_snapshots (external_id);
CREATE INDEX ix_revisions_post_id ON revisions (post_id);
CREATE INDEX ix_post_notes_post_id ON post_notes (post_id);
CREATE INDEX ix_users_handle ON users (handle);
CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id);
CREATE INDEX ix_links_campaign ON links (campaign);
CREATE INDEX ix_link_clicks_link_id ON link_clicks (link_id);
CREATE INDEX ix_webhook_deliveries_next_attempt_at ON webhook_deliveries (next_attempt_at);
CREATE INDEX ix_webhook_deliveries_webhook_id ON webhook_deliveries (webhook_id);
CREATE UNIQUE INDEX ix_waitlist_entries_email_hash ON waitlist_entries (email_hash);
CREATE INDEX ix_bio_subscribers_page_id ON bio_subscribers (page_id);
COMMIT;
