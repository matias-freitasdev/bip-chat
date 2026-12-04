# Diff Details

Date : 2026-12-03 03:22:36

Directory /home/matias/Projetos/bip-chat

Total : 131 files,  23623 codes, 1915 comments, 3645 blanks, all 29183 lines

[Summary](results.md) / [Details](details.md) / [Diff Summary](diff.md) / Diff Details

## Files
| filename | language | code | comment | blank | total |
| :--- | :--- | ---: | ---: | ---: | ---: |
| [README.md](/README.md) | Markdown | 1 | 0 | 0 | 1 |
| [alembic.ini](/alembic.ini) | Ini | 1 | 0 | 0 | 1 |
| [alembic/env.py](/alembic/env.py) | Python | 45 | 10 | 9 | 64 |
| [alembic/versions/3f4a5b6c7d8e\_add\_friendships\_table.py](/alembic/versions/3f4a5b6c7d8e_add_friendships_table.py) | Python | 63 | 16 | 14 | 93 |
| [alembic/versions/4e5f6a7b8c9d\_add\_index\_messages\_conversation\_created\_at.py](/alembic/versions/4e5f6a7b8c9d_add_index_messages_conversation_created_at.py) | Python | 19 | 10 | 8 | 37 |
| [alembic/versions/6a7b8c9d0e1f\_create\_groups\_and\_members.py](/alembic/versions/6a7b8c9d0e1f_create_groups_and_members.py) | Python | 59 | 11 | 11 | 81 |
| [alembic/versions/7a8b9c0d1e2f\_create\_notifications\_and\_invitations.py](/alembic/versions/7a8b9c0d1e2f_create_notifications_and_invitations.py) | Python | 110 | 10 | 9 | 129 |
| [alembic/versions/8b9c0d1e2f3a\_add\_profile\_fields.py](/alembic/versions/8b9c0d1e2f3a_add_profile_fields.py) | Python | 19 | 10 | 8 | 37 |
| [alembic/versions/9c0d1e2f3a4b\_add\_password\_version.py](/alembic/versions/9c0d1e2f3a4b_add_password_version.py) | Python | 11 | 10 | 8 | 29 |
| [alembic/versions/a1b2c3d4e5f6\_add\_channels\_table.py](/alembic/versions/a1b2c3d4e5f6_add_channels_table.py) | Python | 129 | 23 | 18 | 170 |
| [alembic/versions/a7b8c9d0e1f2\_invite\_code.py](/alembic/versions/a7b8c9d0e1f2_invite_code.py) | Python | 15 | 10 | 8 | 33 |
| [alembic/versions/b2c3d4e5f6a7\_reply\_to\_id.py](/alembic/versions/b2c3d4e5f6a7_reply_to_id.py) | Python | 21 | 10 | 8 | 39 |
| [alembic/versions/c3d4e5f6a7b8\_profile\_frame\_id.py](/alembic/versions/c3d4e5f6a7b8_profile_frame_id.py) | Python | 11 | 10 | 8 | 29 |
| [alembic/versions/d4e5f6a7b8c9\_profile\_color.py](/alembic/versions/d4e5f6a7b8c9_profile_color.py) | Python | 11 | 10 | 8 | 29 |
| [alembic/versions/e5f6a7b8c9d0\_channel\_categories.py](/alembic/versions/e5f6a7b8c9d0_channel_categories.py) | Python | 37 | 10 | 11 | 58 |
| [alembic/versions/f6a7b8c9d0e1\_dm\_pair\_key.py](/alembic/versions/f6a7b8c9d0e1_dm_pair_key.py) | Python | 26 | 12 | 9 | 47 |
| [alembic/versions/g1h2i3j4k5l6\_message\_deletion.py](/alembic/versions/g1h2i3j4k5l6_message_deletion.py) | Python | 19 | 8 | 7 | 34 |
| [alembic/versions/h2i3j4k5l6m7\_group\_roles.py](/alembic/versions/h2i3j4k5l6m7_group_roles.py) | Python | 62 | 10 | 15 | 87 |
| [alembic/versions/i3j4k5l6m7n8\_member\_roles.py](/alembic/versions/i3j4k5l6m7n8_member_roles.py) | Python | 103 | 14 | 15 | 132 |
| [app/core/security.py](/app/core/security.py) | Python | 38 | 8 | 12 | 58 |
| [app/database/database.py](/app/database/database.py) | Python | 8 | 5 | 1 | 14 |
| [app/main.py](/app/main.py) | Python | 25 | 1 | 1 | 27 |
| [app/models/channel.py](/app/models/channel.py) | Python | 30 | 0 | 9 | 39 |
| [app/models/conversation.py](/app/models/conversation.py) | Python | 4 | 0 | 0 | 4 |
| [app/models/friendship.py](/app/models/friendship.py) | Python | 16 | 0 | 5 | 21 |
| [app/models/group.py](/app/models/group.py) | Python | 41 | 10 | 17 | 68 |
| [app/models/group\_invitation.py](/app/models/group_invitation.py) | Python | 23 | 0 | 5 | 28 |
| [app/models/message.py](/app/models/message.py) | Python | 9 | 0 | 0 | 9 |
| [app/models/notification.py](/app/models/notification.py) | Python | 27 | 0 | 5 | 32 |
| [app/models/user.py](/app/models/user.py) | Python | 8 | 2 | 2 | 12 |
| [app/repository/channel.py](/app/repository/channel.py) | Python | 53 | 0 | 13 | 66 |
| [app/repository/channel\_category.py](/app/repository/channel_category.py) | Python | 64 | 2 | 13 | 79 |
| [app/repository/conversation.py](/app/repository/conversation.py) | Python | 100 | 15 | 5 | 120 |
| [app/repository/friendship.py](/app/repository/friendship.py) | Python | 82 | 9 | 17 | 108 |
| [app/repository/group.py](/app/repository/group.py) | Python | 210 | 12 | 37 | 259 |
| [app/repository/group\_invitation.py](/app/repository/group_invitation.py) | Python | 78 | 0 | 12 | 90 |
| [app/repository/notification.py](/app/repository/notification.py) | Python | 105 | 4 | 13 | 122 |
| [app/repository/profile.py](/app/repository/profile.py) | Python | 67 | 0 | 13 | 80 |
| [app/routers/category.py](/app/routers/category.py) | Python | 75 | 5 | 16 | 96 |
| [app/routers/channel.py](/app/routers/channel.py) | Python | 98 | 6 | 18 | 122 |
| [app/routers/conversation.py](/app/routers/conversation.py) | Python | 6 | 0 | 0 | 6 |
| [app/routers/friendship.py](/app/routers/friendship.py) | Python | 88 | 12 | 23 | 123 |
| [app/routers/group.py](/app/routers/group.py) | Python | 395 | 43 | 67 | 505 |
| [app/routers/group\_invitation.py](/app/routers/group_invitation.py) | Python | 83 | 4 | 14 | 101 |
| [app/routers/message.py](/app/routers/message.py) | Python | 45 | 3 | 5 | 53 |
| [app/routers/notification.py](/app/routers/notification.py) | Python | 102 | 6 | 18 | 126 |
| [app/routers/profile.py](/app/routers/profile.py) | Python | 111 | 12 | 30 | 153 |
| [app/routers/user.py](/app/routers/user.py) | Python | 24 | 1 | 4 | 29 |
| [app/routers/websocket.py](/app/routers/websocket.py) | Python | 152 | 8 | 10 | 170 |
| [app/schemas/channel.py](/app/schemas/channel.py) | Python | 44 | 6 | 21 | 71 |
| [app/schemas/conversation.py](/app/schemas/conversation.py) | Python | 6 | 0 | 0 | 6 |
| [app/schemas/friendship.py](/app/schemas/friendship.py) | Python | 19 | 0 | 8 | 27 |
| [app/schemas/group.py](/app/schemas/group.py) | Python | 70 | 6 | 40 | 116 |
| [app/schemas/group\_invitation.py](/app/schemas/group_invitation.py) | Python | 31 | 0 | 15 | 46 |
| [app/schemas/message.py](/app/schemas/message.py) | Python | 9 | 0 | 1 | 10 |
| [app/schemas/notification.py](/app/schemas/notification.py) | Python | 42 | 0 | 16 | 58 |
| [app/schemas/profile.py](/app/schemas/profile.py) | Python | 32 | 7 | 16 | 55 |
| [app/schemas/user.py](/app/schemas/user.py) | Python | 10 | 0 | 0 | 10 |
| [app/services/channel.py](/app/services/channel.py) | Python | 256 | 43 | 43 | 342 |
| [app/services/channel\_category.py](/app/services/channel_category.py) | Python | 160 | 20 | 32 | 212 |
| [app/services/conversation.py](/app/services/conversation.py) | Python | 218 | 32 | 23 | 273 |
| [app/services/friendship.py](/app/services/friendship.py) | Python | 383 | 45 | 58 | 486 |
| [app/services/group.py](/app/services/group.py) | Python | 663 | 134 | 105 | 902 |
| [app/services/group\_invitation.py](/app/services/group_invitation.py) | Python | 311 | 31 | 44 | 386 |
| [app/services/notification.py](/app/services/notification.py) | Python | 127 | 26 | 21 | 174 |
| [app/services/profile.py](/app/services/profile.py) | Python | 241 | 59 | 61 | 361 |
| [app/services/user.py](/app/services/user.py) | Python | 4 | 0 | 0 | 4 |
| [app/utils/rate\_limit.py](/app/utils/rate_limit.py) | Python | 27 | 10 | 11 | 48 |
| [app/utils/upload.py](/app/utils/upload.py) | Python | 211 | 37 | 53 | 301 |
| [app/websocket/connection\_manager.py](/app/websocket/connection_manager.py) | Python | 61 | 29 | 18 | 108 |
| [bip-chat-redesign/api/confirmedContracts.js](/bip-chat-redesign/api/confirmedContracts.js) | JavaScript | 74 | 34 | 12 | 120 |
| [bip-chat-redesign/api/integrationAdapters.js](/bip-chat-redesign/api/integrationAdapters.js) | JavaScript | 97 | 9 | 11 | 117 |
| [bip-chat-redesign/components/contextSidebar.js](/bip-chat-redesign/components/contextSidebar.js) | JavaScript | 321 | 6 | 37 | 364 |
| [bip-chat-redesign/components/globalRail.js](/bip-chat-redesign/components/globalRail.js) | JavaScript | 93 | 7 | 13 | 113 |
| [bip-chat-redesign/components/mainStage.js](/bip-chat-redesign/components/mainStage.js) | JavaScript | 163 | 4 | 16 | 183 |
| [bip-chat-redesign/components/uiPrimitives.js](/bip-chat-redesign/components/uiPrimitives.js) | JavaScript | 120 | 3 | 13 | 136 |
| [bip-chat-redesign/core/apiClient.js](/bip-chat-redesign/core/apiClient.js) | JavaScript | 70 | 3 | 15 | 88 |
| [bip-chat-redesign/core/authService.js](/bip-chat-redesign/core/authService.js) | JavaScript | 225 | 12 | 34 | 271 |
| [bip-chat-redesign/core/permissions.js](/bip-chat-redesign/core/permissions.js) | JavaScript | 27 | 4 | 9 | 40 |
| [bip-chat-redesign/core/soundManager.js](/bip-chat-redesign/core/soundManager.js) | JavaScript | 34 | 4 | 7 | 45 |
| [bip-chat-redesign/core/store.js](/bip-chat-redesign/core/store.js) | JavaScript | 82 | 10 | 4 | 96 |
| [bip-chat-redesign/core/wsClient.js](/bip-chat-redesign/core/wsClient.js) | JavaScript | 185 | 8 | 31 | 224 |
| [bip-chat-redesign/demo/demoFixture.js](/bip-chat-redesign/demo/demoFixture.js) | JavaScript | 115 | 5 | 9 | 129 |
| [bip-chat-redesign/index.html](/bip-chat-redesign/index.html) | HTML | 116 | 1 | 6 | 123 |
| [bip-chat-redesign/main.js](/bip-chat-redesign/main.js) | JavaScript | 351 | 18 | 52 | 421 |
| [bip-chat-redesign/services/channelService.js](/bip-chat-redesign/services/channelService.js) | JavaScript | 70 | 11 | 16 | 97 |
| [bip-chat-redesign/services/conversationService.js](/bip-chat-redesign/services/conversationService.js) | JavaScript | 119 | 10 | 22 | 151 |
| [bip-chat-redesign/services/friendshipService.js](/bip-chat-redesign/services/friendshipService.js) | JavaScript | 102 | 17 | 18 | 137 |
| [bip-chat-redesign/services/groupInvitationService.js](/bip-chat-redesign/services/groupInvitationService.js) | JavaScript | 48 | 8 | 11 | 67 |
| [bip-chat-redesign/services/groupService.js](/bip-chat-redesign/services/groupService.js) | JavaScript | 99 | 13 | 25 | 137 |
| [bip-chat-redesign/services/notificationService.js](/bip-chat-redesign/services/notificationService.js) | JavaScript | 91 | 7 | 15 | 113 |
| [bip-chat-redesign/services/notificationWsService.js](/bip-chat-redesign/services/notificationWsService.js) | JavaScript | 153 | 5 | 26 | 184 |
| [bip-chat-redesign/styles/base.css](/bip-chat-redesign/styles/base.css) | PostCSS | 278 | 17 | 26 | 321 |
| [bip-chat-redesign/styles/components.css](/bip-chat-redesign/styles/components.css) | PostCSS | 515 | 16 | 15 | 546 |
| [bip-chat-redesign/styles/layout.css](/bip-chat-redesign/styles/layout.css) | PostCSS | 94 | 6 | 10 | 110 |
| [bip-chat-redesign/styles/responsive.css](/bip-chat-redesign/styles/responsive.css) | PostCSS | 41 | 6 | 5 | 52 |
| [bip-chat-redesign/styles/tokens.css](/bip-chat-redesign/styles/tokens.css) | PostCSS | 82 | 13 | 16 | 111 |
| [bip-chat-redesign/tests/auth-test.html](/bip-chat-redesign/tests/auth-test.html) | HTML | 351 | 1 | 27 | 379 |
| [bip-chat-redesign/tests/auth-test.js](/bip-chat-redesign/tests/auth-test.js) | JavaScript | 134 | 13 | 20 | 167 |
| [bip-chat-redesign/tests/bloco5-test.js](/bip-chat-redesign/tests/bloco5-test.js) | JavaScript | 293 | 69 | 41 | 403 |
| [bip-chat-redesign/views/authView.js](/bip-chat-redesign/views/authView.js) | JavaScript | 227 | 15 | 33 | 275 |
| [bip-chat-redesign/views/conversationView.js](/bip-chat-redesign/views/conversationView.js) | JavaScript | 254 | 11 | 37 | 302 |
| [bip-chat-redesign/views/friendshipView.js](/bip-chat-redesign/views/friendshipView.js) | JavaScript | 359 | 8 | 38 | 405 |
| [bip-chat-redesign/views/groupInvitationView.js](/bip-chat-redesign/views/groupInvitationView.js) | JavaScript | 177 | 2 | 26 | 205 |
| [bip-chat-redesign/views/groupView.js](/bip-chat-redesign/views/groupView.js) | JavaScript | 575 | 4 | 55 | 634 |
| [bip-chat-redesign/views/notificationView.js](/bip-chat-redesign/views/notificationView.js) | JavaScript | 185 | 5 | 18 | 208 |
| [bip-chat-redesign/views/settingsView.js](/bip-chat-redesign/views/settingsView.js) | JavaScript | 150 | 9 | 23 | 182 |
| [docker-compose.yml](/docker-compose.yml) | YAML | 23 | 0 | 2 | 25 |
| [docker/init-db.sql](/docker/init-db.sql) | MS SQL | 2 | 3 | 1 | 6 |
| [index.html](/index.html) | HTML | -680 | -11 | -74 | -765 |
| [indicador.html](/indicador.html) | HTML | 121 | 17 | 11 | 149 |
| [pytest.ini](/pytest.ini) | Ini | 1 | 0 | 0 | 1 |
| [requirements.txt](/requirements.txt) | pip requirements | 1 | 0 | 0 | 1 |
| [serve\_frontend.py](/serve_frontend.py) | Python | 87 | 14 | 22 | 123 |
| [static/sounds/README.md](/static/sounds/README.md) | Markdown | 24 | 0 | 13 | 37 |
| [template.html](/template.html) | HTML | 772 | -11 | 48 | 809 |
| [tests/conftest.py](/tests/conftest.py) | Python | 172 | 30 | 39 | 241 |
| [tests/test\_auth.py](/tests/test_auth.py) | Python | 413 | 64 | 121 | 598 |
| [tests/test\_channel.py](/tests/test_channel.py) | Python | 174 | 0 | 46 | 220 |
| [tests/test\_channel\_migration.py](/tests/test_channel_migration.py) | Python | 288 | 34 | 62 | 384 |
| [tests/test\_channel\_router.py](/tests/test_channel_router.py) | Python | 381 | 48 | 92 | 521 |
| [tests/test\_channel\_service.py](/tests/test_channel_service.py) | Python | 310 | 11 | 63 | 384 |
| [tests/test\_channel\_websocket.py](/tests/test_channel_websocket.py) | Python | 303 | 49 | 74 | 426 |
| [tests/test\_dm\_deduplication.py](/tests/test_dm_deduplication.py) | Python | 58 | 8 | 18 | 84 |
| [tests/test\_group\_invitations.py](/tests/test_group_invitations.py) | Python | 224 | 32 | 68 | 324 |
| [tests/test\_group\_roles.py](/tests/test_group_roles.py) | Python | 445 | 75 | 131 | 651 |
| [tests/test\_groups.py](/tests/test_groups.py) | Python | 534 | 98 | 105 | 737 |
| [tests/test\_notifications.py](/tests/test_notifications.py) | Python | 339 | 44 | 74 | 457 |
| [tests/test\_profile.py](/tests/test_profile.py) | Python | 723 | 99 | 160 | 982 |
| [tests/test\_websocket.py](/tests/test_websocket.py) | Python | 54 | 8 | 8 | 70 |
| [veja.html](/veja.html) | HTML | 6,530 | 62 | 624 | 7,216 |

[Summary](results.md) / [Details](details.md) / [Diff Summary](diff.md) / Diff Details