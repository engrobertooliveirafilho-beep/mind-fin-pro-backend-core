import hashlib
import json
import os
from pathlib import Path

import pytest

from mind_trader.app.backtest.massive_cluster import (
    resolve_financial_authority
)

import tempfile
import atexit
_fixture_dir=tempfile.TemporaryDirectory()
atexit.register(_fixture_dir.cleanup)
authority=Path(_fixture_dir.name)/"authority.json"
authority.write_text(
    json.dumps({'schema': 'P11_FINANCIAL_AUTHORITY_CANDIDATE_V1', 'metadata_sha256': 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'acquisition_authority_sha256': 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb', 'instruments': [{'symbol': 'AUDUSD', 'broker_symbol': 'AUDUSD', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'USD', 'chart_price_reference': 'BID', 'point': 1e-05, 'tick_size': 1e-05, 'tick_value_current': 1.0, 'tick_value_profit_current': 1.0, 'tick_value_loss_current': 1.0, 'contract_size': 100000.0, 'trade_calc_mode': 0, 'volume_min': 0.01, 'volume_max': 50.0, 'volume_step': 0.01, 'spread_points_current': 4, 'spread_price_current': 4e-05, 'swap_mode': 1, 'swap_long_current': -3.38, 'swap_short_current': -5.39, 'swap_rollover3days': 3, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': '575425db56c87c744435c001d9102436e47215a6e0ee1eb996d5edbab27d966a'}, {'timeframe': 'M30', 'source_sha256': 'd166c42326403ba207465a96cc7c66623d545aeb26b94c130d1b6673e3b638c1'}, {'timeframe': 'H1', 'source_sha256': '1bc81b62ee08450b137ff217e90ebc7ab8437bd5db7b4bf6ebb8223c504c3818'}, {'timeframe': 'H4', 'source_sha256': 'e10ead4ba0d0abe184bf4133977b876c07b278fdc26fc984cde1d11346b00bb0'}, {'timeframe': 'D1', 'source_sha256': '412d5a9538b527bf5d2dca9d630b89b8db27ffde21d3afedcd48931574c713ed'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'EURUSD', 'broker_symbol': 'EURUSD', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'USD', 'chart_price_reference': 'BID', 'point': 1e-05, 'tick_size': 1e-05, 'tick_value_current': 1.0, 'tick_value_profit_current': 1.0, 'tick_value_loss_current': 1.0, 'contract_size': 100000.0, 'trade_calc_mode': 0, 'volume_min': 0.01, 'volume_max': 50.0, 'volume_step': 0.01, 'spread_points_current': 2, 'spread_price_current': 2e-05, 'swap_mode': 1, 'swap_long_current': -10.11, 'swap_short_current': 0.52, 'swap_rollover3days': 3, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': 'b5b0e83f0637c5fa5bb858722d0e39e376c860b015560bd09b887a86e0bb4c76'}, {'timeframe': 'M30', 'source_sha256': '7dae777ff2c9c45cdea54f2dbdfa20a0827c07429aa8764c1382dc1ad290e890'}, {'timeframe': 'H1', 'source_sha256': 'b97fd771719e10e3edd3880887fbae828b165238945108158d6e67c2ec2d694c'}, {'timeframe': 'H4', 'source_sha256': '4876cff26c979a740fe1b35e885a6164534f705c45fc8c690b86493d407c6c1d'}, {'timeframe': 'D1', 'source_sha256': '6bb6ac2017c7cd4e8e2e73ece156cdccd1a26aa605ad150192c701c1e29aff49'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'GBPUSD', 'broker_symbol': 'GBPUSD', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'USD', 'chart_price_reference': 'BID', 'point': 1e-05, 'tick_size': 1e-05, 'tick_value_current': 1.0, 'tick_value_profit_current': 1.0, 'tick_value_loss_current': 1.0, 'contract_size': 100000.0, 'trade_calc_mode': 0, 'volume_min': 0.01, 'volume_max': 50.0, 'volume_step': 0.01, 'spread_points_current': 3, 'spread_price_current': 3.0000000000000004e-05, 'swap_mode': 1, 'swap_long_current': -5.17, 'swap_short_current': -4.73, 'swap_rollover3days': 3, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': 'ffb16d9d4b5ab0737ce1ae965a434d27cec58aded65a7a782eda4508fa2183ad'}, {'timeframe': 'M30', 'source_sha256': 'f21c3d59d9198fe9394e7b8a7c0f5df326c4db0a07067410a3ecd04795d1114f'}, {'timeframe': 'H1', 'source_sha256': 'bc8c85561c5c14e34782807eca783964ad2ee8252e75b41e00a8a9f2d3162172'}, {'timeframe': 'H4', 'source_sha256': 'f80f8ac84bf94a50f78e212603f3434ec1253257feb98ca8b0c5da3b3f7d8979'}, {'timeframe': 'D1', 'source_sha256': 'a47ec5cef18a87a1fe12a276d52372469c2a9033d8e9134554f52c8320cee19b'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'GER40', 'broker_symbol': 'GER40.cash', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'EUR', 'chart_price_reference': 'BID', 'point': 0.01, 'tick_size': 0.01, 'tick_value_current': 0.0109053, 'tick_value_profit_current': 0.0109053, 'tick_value_loss_current': 0.010905499999999999, 'contract_size': 1.0, 'trade_calc_mode': 4, 'volume_min': 0.01, 'volume_max': 1000.0, 'volume_step': 0.01, 'spread_points_current': 113, 'spread_price_current': 1.1300000000000001, 'swap_mode': 1, 'swap_long_current': -496.74, 'swap_short_current': -50.13, 'swap_rollover3days': 5, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': '3c9e86c34d1d626b440bfaf7398d6b5bb0dff7b912f9f3b5b7dcbe5e956a26ff'}, {'timeframe': 'M30', 'source_sha256': 'b46108f9375cb5968137177aeaf00b377cee5eb2df2c99aee744a07cbffb8c0f'}, {'timeframe': 'H1', 'source_sha256': '969dbe1e3435a123e65e83a67c7ce83c03fc992a826a511f49e33adcd8480c4d'}, {'timeframe': 'H4', 'source_sha256': '25abb03a38b8c60c890a42efd2bf1ef27fdedb59fa086b5014f02360859ee4c2'}, {'timeframe': 'D1', 'source_sha256': 'b439a312a161da1df3f7a4520129c738e1d117452dac81b4633768b6b34662e7'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'JP225', 'broker_symbol': 'JP225.cash', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'JPY', 'chart_price_reference': 'BID', 'point': 0.01, 'tick_size': 0.01, 'tick_value_current': 0.0006262250527594606, 'tick_value_profit_current': 0.0006262250527594606, 'tick_value_loss_current': 0.0006262368177149872, 'contract_size': 10.0, 'trade_calc_mode': 4, 'volume_min': 0.01, 'volume_max': 200.0, 'volume_step': 0.01, 'spread_points_current': 1000, 'spread_price_current': 10.0, 'swap_mode': 1, 'swap_long_current': -884.38, 'swap_short_current': -364.16, 'swap_rollover3days': 5, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': '3b6937fc7a60faf837e63e2cba6ed7b2017eda06575114a389684b0c1087a7ed'}, {'timeframe': 'M30', 'source_sha256': '14a7dc2865c311ed4ca0e0e5aa784080fc5ddb8b4e28010cb0b1ccaece438186'}, {'timeframe': 'H1', 'source_sha256': 'bbe8e443139f1a0e672c910520de6251b668276dccdba08b934ad3d913644a2b'}, {'timeframe': 'H4', 'source_sha256': '723ff97057883ffc30ba3693027eba53940ca21f4ae01e5fa6f4d47e5db01dbf'}, {'timeframe': 'D1', 'source_sha256': '1d001e36151f70ea0f0dfd69e3fec4b104cc61b3df7a94f52c931de1d8a06062'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'NZDUSD', 'broker_symbol': 'NZDUSD', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'USD', 'chart_price_reference': 'BID', 'point': 1e-05, 'tick_size': 1e-05, 'tick_value_current': 1.0, 'tick_value_profit_current': 1.0, 'tick_value_loss_current': 1.0, 'contract_size': 100000.0, 'trade_calc_mode': 0, 'volume_min': 0.01, 'volume_max': 50.0, 'volume_step': 0.01, 'spread_points_current': 6, 'spread_price_current': 6.000000000000001e-05, 'swap_mode': 1, 'swap_long_current': -4.72, 'swap_short_current': -0.47, 'swap_rollover3days': 3, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': 'e1b7afe9789ae504180243041079ce5424460513ff22c9b2c239ab32a04f8ff6'}, {'timeframe': 'M30', 'source_sha256': '811933fabc72175509149d88ec99a45f348966a0eca59cb0f3e8498060e965e8'}, {'timeframe': 'H1', 'source_sha256': '5c702b4b32edcc0b7062d7b64f8f5ce1cd2405c34566297c87d5bc46838f188f'}, {'timeframe': 'H4', 'source_sha256': '9d4da66cf0eb7d9979f24d6739de1ce6b7198d4d181ae22c4a73289f6d0d1023'}, {'timeframe': 'D1', 'source_sha256': 'b317267b83085eb3c6187c513334ddceebf12b004ff90cc6441520ea0657a931'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'UK100', 'broker_symbol': 'UK100.cash', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'GBP', 'chart_price_reference': 'BID', 'point': 0.01, 'tick_size': 0.01, 'tick_value_current': 0.013063799999999999, 'tick_value_profit_current': 0.013063799999999999, 'tick_value_loss_current': 0.0130641, 'contract_size': 1.0, 'trade_calc_mode': 4, 'volume_min': 0.01, 'volume_max': 1000.0, 'volume_step': 0.01, 'spread_points_current': 65, 'spread_price_current': 0.65, 'swap_mode': 1, 'swap_long_current': -268.49, 'swap_short_current': 8.85, 'swap_rollover3days': 5, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': '0d75acfeae9d7b73067cfcccbcd982c2c24e8b03e5f3b6c066eaef87dbf7cb3a'}, {'timeframe': 'M30', 'source_sha256': '83d0af9249a3c5c399f2ba363618798daed49d3f41faa7f028d024cde99dd8fe'}, {'timeframe': 'H1', 'source_sha256': 'd06792e68ee5a69840bd77ad6d42464317a7113692c7d689cb72fef4d56c528e'}, {'timeframe': 'H4', 'source_sha256': '7e3beae78bc665171eb889096eb087acead61b7bb214407898be45398c3e0a39'}, {'timeframe': 'D1', 'source_sha256': '708ff23bd9fcaede0db460d4056438572c15bc6b9ea9fc6997235a7d835f9460'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'US100', 'broker_symbol': 'US100.cash', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'USD', 'chart_price_reference': 'BID', 'point': 0.01, 'tick_size': 0.01, 'tick_value_current': 0.01, 'tick_value_profit_current': 0.01, 'tick_value_loss_current': 0.01, 'contract_size': 1.0, 'trade_calc_mode': 4, 'volume_min': 0.01, 'volume_max': 1000.0, 'volume_step': 0.01, 'spread_points_current': 165, 'spread_price_current': 1.6500000000000001, 'swap_mode': 1, 'swap_long_current': -636.68, 'swap_short_current': 9.4, 'swap_rollover3days': 5, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': 'b8536ddecb88b0dc839af0367d5bf636a7353e97f52581c5b680acaa369bf32e'}, {'timeframe': 'M30', 'source_sha256': '6d5058a5c10bc993874cfe9bfff173727771d6aca41a864c876565ab33517a48'}, {'timeframe': 'H1', 'source_sha256': '61ff3cb6576161460ec70bb58ed8141e0039a54bf339473830c9fb301621bceb'}, {'timeframe': 'H4', 'source_sha256': '6018fb4bd4f5ec4f8bf471680f8a4389d9bd99e8219897fca27d9a9a2feaab73'}, {'timeframe': 'D1', 'source_sha256': '0b52a375554f66bf019c0e129023845cc46cbdd087b3b5f123d38688aaecefc9'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'US500', 'broker_symbol': 'US500.cash', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'USD', 'chart_price_reference': 'BID', 'point': 0.01, 'tick_size': 0.01, 'tick_value_current': 0.01, 'tick_value_profit_current': 0.01, 'tick_value_loss_current': 0.01, 'contract_size': 1.0, 'trade_calc_mode': 4, 'volume_min': 0.01, 'volume_max': 1000.0, 'volume_step': 0.01, 'spread_points_current': 60, 'spread_price_current': 0.6, 'swap_mode': 1, 'swap_long_current': -170.61, 'swap_short_current': -2.51, 'swap_rollover3days': 5, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': 'edbae89338d8b51226cc04916f27a45e49155c27d134e48b72f82902b07dc3d5'}, {'timeframe': 'M30', 'source_sha256': '08eae753dea65d829b1371b7e526fed543fde38a8e3bf1de2b656d4d95a59bb0'}, {'timeframe': 'H1', 'source_sha256': '41e0225e9f71b4bdfa58f0b7234c4dfabde35c3b4c5a1a93f07163bf035bb9a3'}, {'timeframe': 'H4', 'source_sha256': '0e90c2c81dcc060b32587937074b73be56cae6d7091556b583c5a4ff67ce73fe'}, {'timeframe': 'D1', 'source_sha256': 'ae825caaaf331ff91ed55ceca8ab5c133ee8a6e06e3583dd8c6282723d5736c5'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'USDCAD', 'broker_symbol': 'USDCAD', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'CAD', 'chart_price_reference': 'BID', 'point': 1e-05, 'tick_size': 1e-05, 'tick_value_current': 0.7005204867216341, 'tick_value_profit_current': 0.7005204867216341, 'tick_value_loss_current': 0.7005499316963817, 'contract_size': 100000.0, 'trade_calc_mode': 0, 'volume_min': 0.01, 'volume_max': 50.0, 'volume_step': 0.01, 'spread_points_current': 6, 'spread_price_current': 6.000000000000001e-05, 'swap_mode': 1, 'swap_long_current': 1.01, 'swap_short_current': -12.48, 'swap_rollover3days': 3, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': 'e7dd23c7acadc601e4d3713fd80805e3787101e399b850660da58a47f9fdee8d'}, {'timeframe': 'M30', 'source_sha256': '10f8fd72aa108d5d7479ab34fc5147ddd57da9336eb213d4e448fe0c2f1a5492'}, {'timeframe': 'H1', 'source_sha256': '23c49b281598a2ec0fe91e4fba2812e8c6f6dcf7e9ac4f2bd2162086c80b02e8'}, {'timeframe': 'H4', 'source_sha256': '251abbc756312588d881ee089459d32665bf31693e252cea74d8b8b501946992'}, {'timeframe': 'D1', 'source_sha256': '70555af0a1e80792356096b59e894e23bdd26e3c37bb0d635597db17a423121a'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'USDCHF', 'broker_symbol': 'USDCHF', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'CHF', 'chart_price_reference': 'BID', 'point': 1e-05, 'tick_size': 1e-05, 'tick_value_current': 1.1916536577809027, 'tick_value_profit_current': 1.1916536577809027, 'tick_value_loss_current': 1.1916962604571348, 'contract_size': 100000.0, 'trade_calc_mode': 0, 'volume_min': 0.01, 'volume_max': 50.0, 'volume_step': 0.01, 'spread_points_current': 3, 'spread_price_current': 3.0000000000000004e-05, 'swap_mode': 1, 'swap_long_current': 3.79, 'swap_short_current': -17.35, 'swap_rollover3days': 3, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': 'f16843b53c98d6b95fa5f551ca959ecd97b73f17d74058a2a23a15f28c674241'}, {'timeframe': 'M30', 'source_sha256': 'a18612e10f3c9875d511b5915d5b65f53984e568527af234221e8b389e9225a9'}, {'timeframe': 'H1', 'source_sha256': '1e8154f8eca92a09182660804374a43009c18d51374db8de01fff2c42ab63a75'}, {'timeframe': 'H4', 'source_sha256': 'ba9f15e1a0cfc3902332eaf8a2d55d52a85ba7c7e4582cfdb2226bf58c9378a5'}, {'timeframe': 'D1', 'source_sha256': '5b1fdbc9899b5bac628e356b9e381e58d14b6173f59f2b592e3616c8f1adb3aa'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'USDJPY', 'broker_symbol': 'USDJPY', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'JPY', 'chart_price_reference': 'BID', 'point': 0.001, 'tick_size': 0.001, 'tick_value_current': 0.6262250527594607, 'tick_value_profit_current': 0.6262250527594607, 'tick_value_loss_current': 0.6262368177149871, 'contract_size': 100000.0, 'trade_calc_mode': 0, 'volume_min': 0.01, 'volume_max': 50.0, 'volume_step': 0.01, 'spread_points_current': 3, 'spread_price_current': 0.003, 'swap_mode': 1, 'swap_long_current': 2.87, 'swap_short_current': -21.94, 'swap_rollover3days': 3, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': 'bf970a36f03a1fd4652075ae9d64dd16d530861147d4820ca3bd85c88c20b246'}, {'timeframe': 'M30', 'source_sha256': 'ee87a6afb809db60ffd4cb36d2884d5a063505f45c8f53d5b383fadf8039ec18'}, {'timeframe': 'H1', 'source_sha256': 'ed6f8c70316999d4ef79f7a09119964d26a4d721ec3ac8fc6e546fff1e43a2ec'}, {'timeframe': 'H4', 'source_sha256': '20aa53ff8d7c8d9242672fd2dc6bef2e1800ca77bcf67ac85de4f5631f22a003'}, {'timeframe': 'D1', 'source_sha256': 'bec29744c39bcf1a987826bb45aae8088deb9fddbc43f667cf77f583545a4f11'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}, {'symbol': 'XAUUSD', 'broker_symbol': 'XAUUSD', 'server': 'TEST-SERVER', 'account_currency': 'USD', 'profit_currency': 'USD', 'chart_price_reference': 'BID', 'point': 0.01, 'tick_size': 0.01, 'tick_value_current': 1.0, 'tick_value_profit_current': 1.0, 'tick_value_loss_current': 1.0, 'contract_size': 100.0, 'trade_calc_mode': 4, 'volume_min': 0.01, 'volume_max': 100.0, 'volume_step': 0.01, 'spread_points_current': 47, 'spread_price_current': 0.47000000000000003, 'swap_mode': 1, 'swap_long_current': -65.0, 'swap_short_current': -30.0, 'swap_rollover3days': 3, 'dataset_links': [{'timeframe': 'M15', 'source_sha256': '8cd2dc7aafd911044c349715e7d95c377ac173d8715369093baad60b57c483ca'}, {'timeframe': 'M30', 'source_sha256': '114c685e08d6959ded4073425482e3ee8faae7e42f498daf1bafd5795a163641'}, {'timeframe': 'H1', 'source_sha256': 'ef86fb96bc13700d6f990fd8b28a5617cc374769003b58a0cd071175df87d01b'}, {'timeframe': 'H4', 'source_sha256': 'f4e7a9e1339326bf363f07c372db55475e4ff6a5ae5d16d359645e8744184107'}, {'timeframe': 'D1', 'source_sha256': '185b2d6da92c467fa68d2bbff06354a3a6f2e9a1909ae1b69a7bba22bb9eb230'}], 'current_metadata_verified': True, 'historical_costs_verified': False, 'commission_verified': False, 'slippage_verified': False, 'currency_conversion_verified': False, 'promotion_allowed': False}], 'blocked': [], 'paper_only': True, 'promotion_allowed': False, 'historical_costs_verified': False}),
    encoding="utf-8"
)

digest=hashlib.sha256(authority.read_bytes()).hexdigest()
data=json.loads(authority.read_text(encoding="utf-8-sig"))

instruments=data["instruments"]

def resolve(record,**kwargs):
    link=record["dataset_links"][0]

    args={
        "symbol":record["symbol"],
        "timeframe":link["timeframe"],
        "source_sha256":link["source_sha256"],
        "volume":record["volume_min"],
        "commission":2.0,
        "slippage":0.0
    }

    args.update(kwargs)

    return resolve_financial_authority(
        authority,digest,**args
    )

@pytest.mark.parametrize("record",instruments,
                         ids=[r["symbol"] for r in instruments])
def test_instrument_binding(record):
    if record["profit_currency"]!=record["account_currency"]:
        with pytest.raises(
            ValueError,
            match="VERIFIED_CURRENCY_CONVERSION_REQUIRED"
        ):
            resolve(record)
        return

    r=resolve(record)
    k=r["execution_kwargs"]

    assert k["contract_multiplier"]==pytest.approx(
        record["contract_size"]*record["volume_min"]
    )

    assert k["price_reference"]=="BID"
    assert k["spread_points"]==record["spread_price_current"]
    assert k["cost_per_trade"]==2.0
    assert r["promotion_allowed"] is False
    assert r["historical_costs_verified"] is False

usd=next(
    r for r in instruments
    if r["profit_currency"]==r["account_currency"]
)

@pytest.mark.parametrize("override",[
    {"volume":0},
    {"volume":-1},
    {"volume":float("nan")},
    {"commission":-1},
    {"slippage":-1},
    {"source_sha256":"0"*64},
    {"symbol":"UNKNOWN"},
    {"timeframe":"UNKNOWN"}
])
def test_invalid_inputs(override):
    with pytest.raises(ValueError):
        resolve(usd,**override)

def test_invalid_volume_step():
    with pytest.raises(ValueError):
        resolve(
            usd,
            volume=usd["volume_min"]+usd["volume_step"]/2
        )

def test_authority_tampering(tmp_path):
    p=tmp_path/"authority.json"
    p.write_bytes(authority.read_bytes()+b" ")

    with pytest.raises(
        ValueError,
        match="FINANCIAL_AUTHORITY_HASH_MISMATCH"
    ):
        resolve_financial_authority(
            p,digest,
            symbol=usd["symbol"],
            timeframe=usd["dataset_links"][0]["timeframe"],
            source_sha256=usd["dataset_links"][0]["source_sha256"],
            volume=usd["volume_min"],
            commission=0,
            slippage=0
        )

def test_no_promotion():
    r=resolve(usd)

    assert r["promotion_allowed"] is False
    assert r["scientific_edge_certified"] is False
    assert r["swap_model_verified"] is False
    assert r["commission_verified"] is False
