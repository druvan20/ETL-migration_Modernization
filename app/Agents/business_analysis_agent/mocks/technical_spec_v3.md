# Technical Specification — COBOL-repo-005

**Pipeline ID:** COBOL-repo-005  
**Spec Version:** v1  
**Generated:** 2026-07-02 07:02 UTC by document_code_agent v0.1.0  
**Source Analysis Report:** lar_COBOL-repo-005_c10950  

---

## 1. Pipeline Overview

- **Frequency:** unknown
- **Avg runtime:** n/a minutes
- **SLA:** n/a minutes
- **Field-level coverage:** 100.0% (threshold: 90.0%)

### 1.1 Source Inventory

| File ID | Path | Language | Size Bytes | Parser |
|---|---|---|---|---|
| file_aaed2cb98095 | src/Extracted_ED_Projects/ACCOUNTS/CICSWebServicesTemplate.xml | XML | 8360 | xml |
| file_69754c7fc329 | src/Extracted_ED_Projects/ACCOUNTS/cbl/DRIVER2.cbl | COBOL | 5535 | cobol |
| file_0641d2b21d62 | src/Extracted_ED_Projects/ACCOUNTS/cbl/GETBAL.CBL | COBOL | 17500 | cobol |
| file_ffa9aebc3db2 | src/Extracted_ED_Projects/ACCOUNTS/copybook/REQBAL.cpy | COBOL-Copybook | 768 | cobol_copybook |
| file_495cdaaa09a3 | src/Extracted_ED_Projects/ACCOUNTS/copybook/RESBAL.cpy | COBOL-Copybook | 4795 | cobol_copybook |
| file_0da16a2794d0 | src/Extracted_ED_Projects/ACCOUNTS/json/reqbal.json | JSON | 724 | json |
| file_75db98a6498a | src/Extracted_ED_Projects/ACCOUNTS/json/respbal.json | JSON | 7842 | json |
| file_43e146e6c351 | src/Extracted_ED_Projects/ACCOUNTS/xml/JSONConfig.xml | XML | 361 | xml |
| file_12ce84b351ad | src/Extracted_ED_Projects/LoanCalculator/CalcLoan.cbl | COBOL | 29764 | cobol |
| file_5c264ff31df1 | src/Extracted_ED_Projects/SIGNON/CICSWebServicesTemplate.xml | XML | 8360 | xml |
| file_45553eeee8c0 | src/Extracted_ED_Projects/SIGNON/request.json | JSON | 1145 | json |
| file_0d429d53f3f1 | src/Extracted_ED_Projects/SIGNON/response.json | JSON | 1418 | json |
| file_cdecaf688c42 | src/Extracted_ED_Projects/SIGNON/cbl/DBANK01P.CBL | COBOL | 8430 | cobol |
| file_9e3a40d0080f | src/Extracted_ED_Projects/SIGNON/cbl/DRIVER.cbl | COBOL | 1763 | cobol |
| file_62f2fb5baf46 | src/Extracted_ED_Projects/SIGNON/cbl/SPSWD01P.CBL | COBOL | 21944 | cobol |
| file_e97928832aba | src/Extracted_ED_Projects/SIGNON/cbl/SSECUREP.CBL | COBOL | 4374 | cobol |
| file_8b3cfc026039 | src/Extracted_ED_Projects/SIGNON/cbl/UserVal.cbl | COBOL | 10116 | cobol |
| file_392c56ff650e | src/Extracted_ED_Projects/SIGNON/copybook/CABENDD.cpy | COBOL-Copybook | 2097 | cobol_copybook |
| file_7ceee5ceaed9 | src/Extracted_ED_Projects/SIGNON/copybook/CBANKD01.cpy | COBOL-Copybook | 2016 | cobol_copybook |
| file_8ff36f81690b | src/Extracted_ED_Projects/SIGNON/copybook/CBANKDAT.cpy | COBOL-Copybook | 31662 | cobol_copybook |
| file_a32cfebfed13 | src/Extracted_ED_Projects/SIGNON/copybook/CBANKVCS.cpy | COBOL-Copybook | 2745 | cobol_copybook |
| file_16450e4cfc08 | src/Extracted_ED_Projects/SIGNON/copybook/CBANKX01.CPY | COBOL-Copybook | 2097 | cobol_copybook |
| file_034c78c22093 | src/Extracted_ED_Projects/SIGNON/copybook/CPSWDD01.cpy | COBOL-Copybook | 2340 | cobol_copybook |
| file_380706ca6754 | src/Extracted_ED_Projects/SIGNON/copybook/CPSWDX01.CPY | COBOL-Copybook | 2097 | cobol_copybook |
| file_df1706aa8a16 | src/Extracted_ED_Projects/SIGNON/copybook/REQUEST.cpy | COBOL-Copybook | 877 | cobol_copybook |
| file_77adaf6793c2 | src/Extracted_ED_Projects/SIGNON/copybook/RESPONSE.cpy | COBOL-Copybook | 968 | cobol_copybook |
| file_0126c2e524a3 | src/Extracted_ED_Projects/SIGNON/xml/JSONConfig.xml | XML | 361 | xml |
| file_f32fc1950167 | src/Extracted_ED_Projects/UPDATE/cbl/READADDR.cbl | COBOL | 7191 | cobol |
| file_d5b9feae3668 | src/Extracted_ED_Projects/UPDATE/cbl/READDRVR.cbl | COBOL | 2133 | cobol |
| file_d43701a21d9e | src/Extracted_ED_Projects/UPDATE/cbl/UPDTADDR.cbl | COBOL | 9881 | cobol |
| file_0dc7745466a6 | src/Extracted_ED_Projects/UPDATE/cbl/UPDTDRVR.cbl | COBOL | 2175 | cobol |
| file_1fdd6a424cc6 | src/Extracted_ED_Projects/UPDATE/copybook/CBANKD02.CPY | COBOL-Copybook | 3798 | cobol_copybook |
| file_d219f688ad7d | src/Extracted_ED_Projects/UPDATE/copybook/CBANKVCS.cpy | COBOL-Copybook | 2745 | cobol_copybook |
| file_23f4260c48e3 | src/Extracted_ED_Projects/UPDATE/copybook/READREQ.cpy | COBOL-Copybook | 798 | cobol_copybook |
| file_870a9f0ee990 | src/Extracted_ED_Projects/UPDATE/copybook/READRESP.cpy | COBOL-Copybook | 1339 | cobol_copybook |
| file_d7ff4fbcb8d8 | src/Extracted_ED_Projects/UPDATE/copybook/UPDTREQ.cpy | COBOL-Copybook | 1145 | cobol_copybook |
| file_385d8d3280d7 | src/Extracted_ED_Projects/UPDATE/copybook/UPDTRESP.cpy | COBOL-Copybook | 1381 | cobol_copybook |
| file_5bc4429ea585 | src/Extracted_ED_Projects/UPDATE/json/readreq.json | JSON | 888 | json |
| file_d5207aaea0d6 | src/Extracted_ED_Projects/UPDATE/json/readresp.json | JSON | 2672 | json |
| file_cbf29e2fde4b | src/Extracted_ED_Projects/UPDATE/json/updatereq.json | JSON | 1933 | json |
| file_ad3c18030b35 | src/Extracted_ED_Projects/UPDATE/json/updateresp.json | JSON | 2776 | json |
| file_d45aefb8fab3 | src/Extracted_ED_Projects/UPDATE/xml/JSONConfig.xml | XML | 361 | xml |
| file_4da1a01ec953 | src/modern_UI/AccountBalanceUI/gradle.properties | Java-Properties | 1093 | java_properties |
| file_08d2b1ac78a0 | src/modern_UI/AccountBalanceUI/gradlew.bat | Batch | 2674 | shell |
| file_f850ab41f03b | src/modern_UI/AccountBalanceUI/.idea/compiler.xml | XML | 169 | xml |
| file_8ec828716542 | src/modern_UI/AccountBalanceUI/.idea/gradle.xml | XML | 746 | xml |
| file_028891b03045 | src/modern_UI/AccountBalanceUI/.idea/misc.xml | XML | 583 | xml |
| file_f2a858e6d2e8 | src/modern_UI/AccountBalanceUI/.idea/vcs.xml | XML | 189 | xml |
| file_92d2843a3587 | src/modern_UI/AccountBalanceUI/app/src/androidTest/java/com/example/accountbalanceui/ExampleInstrumentedTest.java | Java | 781 | java |
| file_b868589c06c9 | src/modern_UI/AccountBalanceUI/app/src/main/AndroidManifest.xml | XML | 1005 | xml |
| file_793feb1105d7 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiClient.java | Java | 609 | java |
| file_2a73b81f3629 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiInterface.java | Java | 518 | java |
| file_020ae1f45c65 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/BalanceActivity.java | Java | 5960 | java |
| file_3dcb8943bad0 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginDataSource.java | Java | 4424 | java |
| file_94aa5d5a6aa9 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginRepository.java | Java | 1732 | java |
| file_c39d40e1a7d0 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/Result.java | Java | 1251 | java |
| file_3b180df6bbc7 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/model/LoggedInUser.java | Java | 527 | java |
| file_6d0ce50859a2 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoggedInUserView.java | Java | 507 | java |
| file_041e868ae8a4 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | Java | 5313 | java |
| file_6e8508c1d587 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginFormState.java | Java | 917 | java |
| file_d0a496d52ea9 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginResult.java | Java | 593 | java |
| file_8b9179f8fb72 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | Java | 2198 | java |
| file_1ff12e0dbeb1 | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModelFactory.java | Java | 894 | java |
| file_c462496db2d6 | src/modern_UI/AccountBalanceUI/app/src/main/res/drawable/ic_launcher_background.xml | XML | 5606 | xml |
| file_59a560129b9e | src/modern_UI/AccountBalanceUI/app/src/main/res/drawable-v24/ic_launcher_foreground.xml | XML | 1702 | xml |
| file_37ce25a1eab0 | src/modern_UI/AccountBalanceUI/app/src/main/res/layout/activity_balance.xml | XML | 1364 | xml |
| file_e784a76ba667 | src/modern_UI/AccountBalanceUI/app/src/main/res/layout/activity_login.xml | XML | 2907 | xml |
| file_b6fdbc27195a | src/modern_UI/AccountBalanceUI/app/src/main/res/layout-w1240dp/activity_login.xml | XML | 2907 | xml |
| file_c674350e4f2d | src/modern_UI/AccountBalanceUI/app/src/main/res/layout-w936dp/activity_login.xml | XML | 3411 | xml |
| file_4b0844a08483 | src/modern_UI/AccountBalanceUI/app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml | XML | 272 | xml |
| file_da8efe4d1e19 | src/modern_UI/AccountBalanceUI/app/src/main/res/mipmap-anydpi-v26/ic_launcher_round.xml | XML | 272 | xml |
| file_5d847763cda4 | src/modern_UI/AccountBalanceUI/app/src/main/res/values/colors.xml | XML | 378 | xml |
| file_4984ec937a8c | src/modern_UI/AccountBalanceUI/app/src/main/res/values/dimens.xml | XML | 210 | xml |
| file_b89866305456 | src/modern_UI/AccountBalanceUI/app/src/main/res/values/strings.xml | XML | 627 | xml |
| file_8e1edbf5572c | src/modern_UI/AccountBalanceUI/app/src/main/res/values/themes.xml | XML | 838 | xml |
| file_6756ce37b279 | src/modern_UI/AccountBalanceUI/app/src/main/res/values-land/dimens.xml | XML | 82 | xml |
| file_aa9b05438f0f | src/modern_UI/AccountBalanceUI/app/src/main/res/values-night/themes.xml | XML | 838 | xml |
| file_378a683d90f9 | src/modern_UI/AccountBalanceUI/app/src/main/res/values-w1240dp/dimens.xml | XML | 83 | xml |
| file_7aa98525d194 | src/modern_UI/AccountBalanceUI/app/src/main/res/values-w600dp/dimens.xml | XML | 82 | xml |
| file_c15ec1586867 | src/modern_UI/AccountBalanceUI/app/src/test/java/com/example/accountbalanceui/ExampleUnitTest.java | Java | 400 | java |
| file_551fda06b04e | src/modern_UI/AccountBalanceUI/gradle/wrapper/gradle-wrapper.properties | Java-Properties | 232 | java_properties |
| file_2ced07c07f4d | src/modern_UI/LoanCalculatorUI/config.py | Python | 639 | python |
| file_7a4a51003cf2 | src/modern_UI/LoanCalculatorUI/run_gnu.py | Python | 2654 | python |
| file_7f67f071876d | src/modern_UI/LoanCalculatorUI/run_mf.py | Python | 2482 | python |

### 1.2 Agent 3 Readiness & HITL Inputs

| Signal | Value |
|---|---|
| Readiness status | Pending HITL |
| Reason | Scale profile is incomplete for target sizing. |
| Safe for lineage/transformation analysis | Yes |
| Safe for target sizing | No - missing scale profile fields |
| Safe for code generation | No - requires HITL/orchestrator approval |
| Missing scale fields | frequency, avg_runtime_minutes, p99_runtime_minutes, sla_minutes, daily_row_volume, peak_row_volume, concurrency_observed |
| Missing target/retention fields | target_cloud, target_runtime_preference, target_storage_preference, target_orchestrator_preference, raw_retention_days, curated_retention_days, archive_retention_days, purge_policy |
| Open questions | 1118 |
| Low-confidence technical flags | 0 |

### 1.3 Required HITL Inputs Before Forward Engineering

| Question ID | Required Input |
|---|---|
| oq_operational_frequency | Confirm the pipeline execution frequency. |
| oq_operational_schedule_cron | Confirm the scheduler cron expression or trigger pattern. |
| oq_operational_timezone | Confirm the timezone used for scheduling and SLA measurement. |
| oq_operational_avg_runtime_minutes | Confirm the current average runtime in minutes. |
| oq_operational_p99_runtime_minutes | Confirm the P99 or worst-case runtime in minutes. |
| oq_operational_sla_minutes | Confirm the SLA target in minutes. |
| oq_operational_daily_row_volume | Confirm the expected daily row volume. |
| oq_operational_peak_row_volume | Confirm the expected peak row volume. |
| oq_operational_concurrency_observed | Confirm observed or expected concurrent pipeline runs. |
| oq_target_target_cloud | Confirm the target cloud or data platform. |
| oq_target_target_runtime_preference | Confirm the preferred target runtime for transformations. |
| oq_target_target_storage_preference | Confirm the preferred target storage or warehouse layer. |
| oq_target_target_orchestrator_preference | Confirm the preferred target orchestration service. |
| oq_target_raw_retention_days | Confirm raw-zone retention in days. |
| oq_target_curated_retention_days | Confirm curated-zone retention in days. |
| oq_target_archive_retention_days | Confirm archive retention in days. |
| oq_target_purge_policy | Confirm the data purge policy. |

## 2. Execution Order & Dependencies

| Order | Step ID | Segment | Operation | Source File | Inputs | Outputs |
|---|---|---|---|---|---|---|
| 1 | java_c4b18f5b | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginResult.java | _none_ | _none_ |
| 2 | cobol_c9a2466a | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/cbl/SPSWD01P.CBL | _none_ | _none_ |
| 3 | java_93f4228e | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 4 | java_c45165d3 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | _none_ | _none_ |
| 5 | java_eeb36e12 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiInterface.java | _none_ | _none_ |
| 6 | cobol_f7fb4139 | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/cbl/UPDTDRVR.cbl | _none_ | _none_ |
| 7 | cobol_11e9ee2d | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/cbl/SPSWD01P.CBL | _none_ | _none_ |
| 8 | java_bcfac3f1 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | _none_ | _none_ |
| 9 | json_6691124a | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/request.json | _none_ | _none_ |
| 10 | java_ed06cba1 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoggedInUserView.java | _none_ | _none_ |
| 11 | xml_4034a970 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/layout-w1240dp/activity_login.xml | _none_ | _none_ |
| 12 | java_0b0dc24d | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginRepository.java | _none_ | _none_ |
| 13 | java_83e14eff | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginResult.java | _none_ | _none_ |
| 14 | xml_92c3603f | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/xml/JSONConfig.xml | _none_ | _none_ |
| 15 | cobol_e30eac45 | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/cbl/UPDTADDR.cbl | _none_ | _none_ |
| 16 | java_75363e08 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginRepository.java | _none_ | _none_ |
| 17 | java_ae64a566 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginDataSource.java | _none_ | _none_ |
| 18 | xml_762a8bc6 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/layout/activity_balance.xml | _none_ | _none_ |
| 19 | java_9c4c794a | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 20 | java_cd9e54b1 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | _none_ | _none_ |
| 21 | xml_b1ca5c67 | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/xml/JSONConfig.xml | _none_ | _none_ |
| 22 | java_216ea2e1 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | _none_ | _none_ |
| 23 | prop_37ed77ad | _n/a_ | custom | src/modern_UI/AccountBalanceUI/gradle/wrapper/gradle-wrapper.properties | _none_ | _none_ |
| 24 | xml_8001f982 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/.idea/vcs.xml | _none_ | _none_ |
| 25 | xml_aabafa47 | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/CICSWebServicesTemplate.xml | _none_ | _none_ |
| 26 | java_f06bf8f4 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginRepository.java | _none_ | _none_ |
| 27 | java_971efa5d | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/BalanceActivity.java | _none_ | _none_ |
| 28 | java_e2506e0d | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/model/LoggedInUser.java | _none_ | _none_ |
| 29 | java_d25ce039 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginFormState.java | _none_ | _none_ |
| 30 | json_2364a79b | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/json/readresp.json | _none_ | _none_ |
| 31 | xml_bc554aaf | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/values/colors.xml | _none_ | _none_ |
| 32 | json_c103e54f | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/json/readreq.json | _none_ | _none_ |
| 33 | java_c917aa5f | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/Result.java | _none_ | _none_ |
| 34 | java_d072f866 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModelFactory.java | _none_ | _none_ |
| 35 | java_5301d466 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginDataSource.java | _none_ | _none_ |
| 36 | cobol_79acdb1e | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/cbl/READADDR.cbl | _none_ | _none_ |
| 37 | java_4e9665ab | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 38 | xml_07dabaf0 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/values/strings.xml | _none_ | _none_ |
| 39 | xml_9b84cd3b | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/drawable-v24/ic_launcher_foreground.xml | _none_ | _none_ |
| 40 | java_3c9d4c36 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginResult.java | _none_ | _none_ |
| 41 | java_78d78bb9 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 42 | xml_ef8b807b | _n/a_ | custom | src/modern_UI/AccountBalanceUI/.idea/misc.xml | _none_ | _none_ |
| 43 | java_9d13db92 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 44 | xml_1bffa2e8 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/values/themes.xml | _none_ | _none_ |
| 45 | java_7cb4a4c9 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginFormState.java | _none_ | _none_ |
| 46 | xml_b1a2ac5f | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/mipmap-anydpi-v26/ic_launcher_round.xml | _none_ | _none_ |
| 47 | json_8621710f | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/json/updateresp.json | _none_ | _none_ |
| 48 | xml_08db1251 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/AndroidManifest.xml | _none_ | _none_ |
| 49 | java_4e24ff6c | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoggedInUserView.java | _none_ | _none_ |
| 50 | java_e3229a38 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | _none_ | _none_ |
| 51 | java_25f53d2e | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginFormState.java | _none_ | _none_ |
| 52 | java_88da5aaf | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 53 | json_154bb8c3 | _n/a_ | custom | src/Extracted_ED_Projects/ACCOUNTS/json/reqbal.json | _none_ | _none_ |
| 54 | java_73981c70 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginDataSource.java | _none_ | _none_ |
| 55 | java_f70151b8 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiInterface.java | _none_ | _none_ |
| 56 | java_e0ea5f38 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginDataSource.java | _none_ | _none_ |
| 57 | java_f1f31651 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 58 | java_38f5efc9 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginFormState.java | _none_ | _none_ |
| 59 | cobol_236350eb | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/cbl/UPDTADDR.cbl | _none_ | _none_ |
| 60 | xml_ac0bf379 | _n/a_ | custom | src/Extracted_ED_Projects/ACCOUNTS/CICSWebServicesTemplate.xml | _none_ | _none_ |
| 61 | java_002d34a1 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/BalanceActivity.java | _none_ | _none_ |
| 62 | java_adb6e783 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/androidTest/java/com/example/accountbalanceui/ExampleInstrumentedTest.java | _none_ | _none_ |
| 63 | java_6aba5850 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 64 | cobol_7348e0c5 | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/cbl/READDRVR.cbl | _none_ | _none_ |
| 65 | java_fc458bdb | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModelFactory.java | _none_ | _none_ |
| 66 | java_925970c5 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginRepository.java | _none_ | _none_ |
| 67 | json_52a20953 | _n/a_ | custom | src/Extracted_ED_Projects/ACCOUNTS/json/respbal.json | _none_ | _none_ |
| 68 | xml_9288c021 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/values-night/themes.xml | _none_ | _none_ |
| 69 | cobol_b4a1aa97 | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/cbl/SPSWD01P.CBL | _none_ | _none_ |
| 70 | java_a78e019b | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/Result.java | _none_ | _none_ |
| 71 | xml_02e3e1e7 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/values-w600dp/dimens.xml | _none_ | _none_ |
| 72 | java_b81ac393 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/Result.java | _none_ | _none_ |
| 73 | java_889fc2ea | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/test/java/com/example/accountbalanceui/ExampleUnitTest.java | _none_ | _none_ |
| 74 | cobol_9af86bfd | _n/a_ | custom | src/Extracted_ED_Projects/ACCOUNTS/cbl/GETBAL.CBL | _none_ | _none_ |
| 75 | cobol_fffc889c | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/cbl/READADDR.cbl | _none_ | _none_ |
| 76 | cobol_b04cf511 | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/cbl/DBANK01P.CBL | _none_ | _none_ |
| 77 | prop_e4511453 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/gradle.properties | _none_ | _none_ |
| 78 | java_3369c344 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 79 | java_7d30922e | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiInterface.java | _none_ | _none_ |
| 80 | java_ae4675ee | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/Result.java | _none_ | _none_ |
| 81 | java_89a2383c | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/test/java/com/example/accountbalanceui/ExampleUnitTest.java | _none_ | _none_ |
| 82 | xml_5d32c4c0 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml | _none_ | _none_ |
| 83 | cobol_a380c9e2 | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/cbl/DRIVER.cbl | _none_ | _none_ |
| 84 | java_92e19408 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/model/LoggedInUser.java | _none_ | _none_ |
| 85 | cobol_7ca0d7ed | _n/a_ | custom | src/Extracted_ED_Projects/ACCOUNTS/cbl/GETBAL.CBL | _none_ | _none_ |
| 86 | cobol_ac2aa00e | _n/a_ | custom | src/Extracted_ED_Projects/ACCOUNTS/cbl/DRIVER2.cbl | _none_ | _none_ |
| 87 | java_62e265f3 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginFormState.java | _none_ | _none_ |
| 88 | xml_5beabd29 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/values-w1240dp/dimens.xml | _none_ | _none_ |
| 89 | java_ce622e6f | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiClient.java | _none_ | _none_ |
| 90 | xml_8db6d514 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/.idea/compiler.xml | _none_ | _none_ |
| 91 | cobol_ee08754e | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/cbl/UPDTADDR.cbl | _none_ | _none_ |
| 92 | java_5f0fc0a7 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/BalanceActivity.java | _none_ | _none_ |
| 93 | java_a18f2552 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | _none_ | _none_ |
| 94 | java_1648baee | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoggedInUserView.java | _none_ | _none_ |
| 95 | java_962d5462 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/model/LoggedInUser.java | _none_ | _none_ |
| 96 | java_037a4bc2 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginRepository.java | _none_ | _none_ |
| 97 | xml_4b590d31 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/values-land/dimens.xml | _none_ | _none_ |
| 98 | xml_f511c969 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/.idea/gradle.xml | _none_ | _none_ |
| 99 | xml_716ba3f1 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/drawable/ic_launcher_background.xml | _none_ | _none_ |
| 100 | cobol_b7381bc6 | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/cbl/SPSWD01P.CBL | _none_ | _none_ |
| 101 | java_79015e2f | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 102 | xml_78399ec5 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/values/dimens.xml | _none_ | _none_ |
| 103 | java_c45cd4d1 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/Result.java | _none_ | _none_ |
| 104 | java_76e34b71 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiInterface.java | _none_ | _none_ |
| 105 | java_6384810f | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | _none_ | _none_ |
| 106 | java_5357229f | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/Result.java | _none_ | _none_ |
| 107 | java_dfa3ebe9 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginRepository.java | _none_ | _none_ |
| 108 | xml_d2288af3 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/layout-w936dp/activity_login.xml | _none_ | _none_ |
| 109 | xml_204622d2 | _n/a_ | custom | src/Extracted_ED_Projects/ACCOUNTS/xml/JSONConfig.xml | _none_ | _none_ |
| 110 | java_de51b046 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 111 | java_26b5187a | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | _none_ | _none_ |
| 112 | xml_573cf827 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/res/layout/activity_login.xml | _none_ | _none_ |
| 113 | json_c9aad260 | _n/a_ | custom | src/Extracted_ED_Projects/SIGNON/response.json | _none_ | _none_ |
| 114 | java_3a958f0a | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginResult.java | _none_ | _none_ |
| 115 | json_85d8bb38 | _n/a_ | custom | src/Extracted_ED_Projects/UPDATE/json/updatereq.json | _none_ | _none_ |
| 116 | java_deed4891 | _n/a_ | custom | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/BalanceActivity.java | _none_ | _none_ |

## 3. Schema Definitions

### CUST-ID

- Key columns: _none_
- PII columns: _none_

### BALANCE-OUT

- Key columns: _none_
- PII columns: _none_

### BRE-INP-INPUT-STRUCTURE

- Key columns: _none_
- PII columns: _none_
- Columns captured: 9

### BRE-OUT-OUTPUT-STRUCTURE

- Key columns: _none_
- PII columns: _none_
- Columns captured: 14

## 4. Table-Level Lineage Fallback

| Target Table | Target Column | Source Tables | Source Columns | Transformation | Via Step |
|---|---|---|---|---|---|
| xml_ac0bf379 | * | file_aaed2cb98095 | * | XML document rooted at mfDirectoryServerRepository | xml_ac0bf379 |
| cobol_ac2aa00e | * | file_69754c7fc329 | * | COBOL program call to GETBAL | cobol_ac2aa00e |
| cobol_7ca0d7ed | * | file_0641d2b21d62 | * | COBOL READ on FILE | cobol_7ca0d7ed |
| cobol_9af86bfd | * | file_0641d2b21d62 | * | COBOL READ on FILE | cobol_9af86bfd |
| json_154bb8c3 | * | file_0da16a2794d0 | * | JSON configuration document with root type dict | json_154bb8c3 |
| json_52a20953 | * | file_75db98a6498a | * | JSON configuration document with root type dict | json_52a20953 |
| xml_204622d2 | * | file_43e146e6c351 | * | XML document rooted at provider_pipeline | xml_204622d2 |
| xml_aabafa47 | * | file_5c264ff31df1 | * | XML document rooted at mfDirectoryServerRepository | xml_aabafa47 |
| json_6691124a | * | file_45553eeee8c0 | * | JSON configuration document with root type dict | json_6691124a |
| json_c9aad260 | * | file_0d429d53f3f1 | * | JSON configuration document with root type dict | json_c9aad260 |
| cobol_b04cf511 | * | file_cdecaf688c42 | * | COBOL READ on FILE | cobol_b04cf511 |
| cobol_a380c9e2 | * | file_9e3a40d0080f | * | COBOL program call to UserVal | cobol_a380c9e2 |
| cobol_c9a2466a | * | file_62f2fb5baf46 | * | COBOL program call to SSECUREP | cobol_c9a2466a |
| cobol_b4a1aa97 | * | file_62f2fb5baf46 | * | COBOL program call to SSECUREP | cobol_b4a1aa97 |
| cobol_b7381bc6 | * | file_62f2fb5baf46 | * | COBOL WRITE on the | cobol_b7381bc6 |
| cobol_11e9ee2d | * | file_62f2fb5baf46 | * | COBOL WRITE on spswd01p | cobol_11e9ee2d |
| xml_b1ca5c67 | * | file_0126c2e524a3 | * | XML document rooted at provider_pipeline | xml_b1ca5c67 |
| cobol_79acdb1e | * | file_f32fc1950167 | * | COBOL READ on request | cobol_79acdb1e |
| cobol_fffc889c | * | file_f32fc1950167 | * | COBOL READ on FILE | cobol_fffc889c |
| cobol_7348e0c5 | * | file_d5b9feae3668 | * | COBOL program call to READADDR | cobol_7348e0c5 |
| cobol_e30eac45 | * | file_d43701a21d9e | * | COBOL WRITE on request | cobol_e30eac45 |
| cobol_236350eb | * | file_d43701a21d9e | * | COBOL READ on FILE | cobol_236350eb |
| cobol_ee08754e | * | file_d43701a21d9e | * | COBOL REWRITE on FILE | cobol_ee08754e |
| cobol_f7fb4139 | * | file_0dc7745466a6 | * | COBOL program call to UPDTADDR | cobol_f7fb4139 |
| json_c103e54f | * | file_5bc4429ea585 | * | JSON configuration document with root type dict | json_c103e54f |
| json_2364a79b | * | file_d5207aaea0d6 | * | JSON configuration document with root type dict | json_2364a79b |
| json_85d8bb38 | * | file_cbf29e2fde4b | * | JSON configuration document with root type dict | json_85d8bb38 |
| json_8621710f | * | file_ad3c18030b35 | * | JSON configuration document with root type dict | json_8621710f |
| xml_92c3603f | * | file_d45aefb8fab3 | * | XML document rooted at provider_pipeline | xml_92c3603f |
| prop_e4511453 | * | file_4da1a01ec953 | * | Java properties configuration with 3 keys | prop_e4511453 |
| xml_8db6d514 | * | file_f850ab41f03b | * | XML document rooted at project | xml_8db6d514 |
| xml_f511c969 | * | file_8ec828716542 | * | XML document rooted at project | xml_f511c969 |
| xml_ef8b807b | * | file_028891b03045 | * | XML document rooted at project | xml_ef8b807b |
| xml_8001f982 | * | file_f2a858e6d2e8 | * | XML document rooted at project | xml_8001f982 |
| java_adb6e783 | * | file_92d2843a3587 | * | Java method useAppContext returns void | java_adb6e783 |
| xml_08db1251 | * | file_b868589c06c9 | * | XML document rooted at manifest | xml_08db1251 |
| java_ce622e6f | * | file_793feb1105d7 | * | Java method getClient returns Retrofit | java_ce622e6f |
| java_eeb36e12 | * | file_2a73b81f3629 | * | Java method getUsername returns Call<ResponseBody> | java_eeb36e12 |
| java_f70151b8 | * | file_2a73b81f3629 | * | Java API endpoint POST cics/signon handled by getUsername | java_f70151b8 |
| java_76e34b71 | * | file_2a73b81f3629 | * | Java method getBalance returns Call<ResponseBody> | java_76e34b71 |
| java_7d30922e | * | file_2a73b81f3629 | * | Java API endpoint POST cics/balnce handled by getBalance | java_7d30922e |
| java_5f0fc0a7 | * | file_020ae1f45c65 | * | Java method onCreate returns void | java_5f0fc0a7 |
| java_002d34a1 | * | file_020ae1f45c65 | * | Java method setContentView returns | java_002d34a1 |
| java_deed4891 | * | file_020ae1f45c65 | * | Java method onResponse returns void | java_deed4891 |
| java_971efa5d | * | file_020ae1f45c65 | * | Java method onFailure returns void | java_971efa5d |
| java_e0ea5f38 | * | file_3dcb8943bad0 | * | Java method login returns Result<LoggedInUser> | java_e0ea5f38 |
| java_ae64a566 | * | file_3dcb8943bad0 | * | Java method onResponse returns void | java_ae64a566 |
| java_5301d466 | * | file_3dcb8943bad0 | * | Java method onFailure returns void | java_5301d466 |
| java_73981c70 | * | file_3dcb8943bad0 | * | Java method logout returns void | java_73981c70 |
| java_dfa3ebe9 | * | file_94aa5d5a6aa9 | * | Java method LoginRepository returns private | java_dfa3ebe9 |
| java_f06bf8f4 | * | file_94aa5d5a6aa9 | * | Java method getInstance returns LoginRepository | java_f06bf8f4 |
| java_75363e08 | * | file_94aa5d5a6aa9 | * | Java method isLoggedIn returns boolean | java_75363e08 |
| java_0b0dc24d | * | file_94aa5d5a6aa9 | * | Java method logout returns void | java_0b0dc24d |
| java_925970c5 | * | file_94aa5d5a6aa9 | * | Java method setLoggedInUser returns void | java_925970c5 |
| java_037a4bc2 | * | file_94aa5d5a6aa9 | * | Java method login returns Result<LoggedInUser> | java_037a4bc2 |
| java_c45cd4d1 | * | file_c39d40e1a7d0 | * | Java method Result returns private | java_c45cd4d1 |
| java_ae4675ee | * | file_c39d40e1a7d0 | * | Java method toString returns String | java_ae4675ee |
| java_a78e019b | * | file_c39d40e1a7d0 | * | Java method Success returns public | java_a78e019b |
| java_c917aa5f | * | file_c39d40e1a7d0 | * | Java method getData returns T | java_c917aa5f |
| java_b81ac393 | * | file_c39d40e1a7d0 | * | Java method Error returns public | java_b81ac393 |
| java_5357229f | * | file_c39d40e1a7d0 | * | Java method getError returns Exception | java_5357229f |
| java_92e19408 | * | file_3b180df6bbc7 | * | Java method LoggedInUser returns public | java_92e19408 |
| java_962d5462 | * | file_3b180df6bbc7 | * | Java method getUserId returns String | java_962d5462 |
| java_e2506e0d | * | file_3b180df6bbc7 | * | Java method getDisplayName returns String | java_e2506e0d |
| java_ed06cba1 | * | file_6d0ce50859a2 | * | Java method LoggedInUserView returns | java_ed06cba1 |
| java_4e24ff6c | * | file_6d0ce50859a2 | * | Java method getDisplayName returns String | java_4e24ff6c |
| java_1648baee | * | file_6d0ce50859a2 | * | Java method getUid returns String | java_1648baee |
| java_6aba5850 | * | file_041e868ae8a4 | * | Java method onCreate returns void | java_6aba5850 |
| java_78d78bb9 | * | file_041e868ae8a4 | * | Java method onChanged returns void | java_78d78bb9 |
| java_79015e2f | * | file_041e868ae8a4 | * | Java method onChanged returns void | java_79015e2f |
| java_88da5aaf | * | file_041e868ae8a4 | * | Java method setResult returns | java_88da5aaf |
| java_9c4c794a | * | file_041e868ae8a4 | * | Java method beforeTextChanged returns void | java_9c4c794a |
| java_3369c344 | * | file_041e868ae8a4 | * | Java method onTextChanged returns void | java_3369c344 |
| java_93f4228e | * | file_041e868ae8a4 | * | Java method afterTextChanged returns void | java_93f4228e |
| java_26b5187a | * | file_041e868ae8a4 | * | Java method onEditorAction returns boolean | java_26b5187a |
| java_9d13db92 | * | file_041e868ae8a4 | * | Java method onClick returns void | java_9d13db92 |
| java_de51b046 | * | file_041e868ae8a4 | * | Java method updateUiWithUser returns void | java_de51b046 |
| java_f1f31651 | * | file_041e868ae8a4 | * | Java method startActivity returns | java_f1f31651 |
| java_4e9665ab | * | file_041e868ae8a4 | * | Java method showLoginFailed returns void | java_4e9665ab |
| java_62e265f3 | * | file_6e8508c1d587 | * | Java method LoginFormState returns | java_62e265f3 |
| java_7cb4a4c9 | * | file_6e8508c1d587 | * | Java method LoginFormState returns | java_7cb4a4c9 |
| java_25f53d2e | * | file_6e8508c1d587 | * | Java method getUsernameError returns Integer | java_25f53d2e |
| java_d25ce039 | * | file_6e8508c1d587 | * | Java method getPasswordError returns Integer | java_d25ce039 |
| java_38f5efc9 | * | file_6e8508c1d587 | * | Java method isDataValid returns boolean | java_38f5efc9 |
| java_3a958f0a | * | file_d0a496d52ea9 | * | Java method LoginResult returns | java_3a958f0a |
| java_3c9d4c36 | * | file_d0a496d52ea9 | * | Java method LoginResult returns | java_3c9d4c36 |
| java_c4b18f5b | * | file_d0a496d52ea9 | * | Java method getSuccess returns LoggedInUserView | java_c4b18f5b |
| java_83e14eff | * | file_d0a496d52ea9 | * | Java method getError returns String | java_83e14eff |
| java_bcfac3f1 | * | file_8b9179f8fb72 | * | Java method LoginViewModel returns | java_bcfac3f1 |
| java_216ea2e1 | * | file_8b9179f8fb72 | * | Java method getLoginFormState returns LiveData<LoginFormState> | java_216ea2e1 |
| java_c45165d3 | * | file_8b9179f8fb72 | * | Java method getLoginResult returns LiveData<LoginResult> | java_c45165d3 |
| java_cd9e54b1 | * | file_8b9179f8fb72 | * | Java method login returns void | java_cd9e54b1 |
| java_a18f2552 | * | file_8b9179f8fb72 | * | Java method loginDataChanged returns void | java_a18f2552 |
| java_e3229a38 | * | file_8b9179f8fb72 | * | Java method isUserNameValid returns boolean | java_e3229a38 |
| java_6384810f | * | file_8b9179f8fb72 | * | Java method isPasswordValid returns boolean | java_6384810f |
| java_fc458bdb | * | file_1ff12e0dbeb1 | * | Java method create returns <T extends ViewModel> T | java_fc458bdb |
| java_d072f866 | * | file_1ff12e0dbeb1 | * | Java method IllegalArgumentException returns throw new | java_d072f866 |
| xml_716ba3f1 | * | file_c462496db2d6 | * | XML document rooted at vector | xml_716ba3f1 |
| xml_9b84cd3b | * | file_59a560129b9e | * | XML document rooted at vector | xml_9b84cd3b |
| xml_762a8bc6 | * | file_37ce25a1eab0 | * | XML document rooted at ScrollView | xml_762a8bc6 |
| xml_573cf827 | * | file_e784a76ba667 | * | XML document rooted at androidx.constraintlayout.widget.ConstraintLayout | xml_573cf827 |
| xml_4034a970 | * | file_b6fdbc27195a | * | XML document rooted at androidx.constraintlayout.widget.ConstraintLayout | xml_4034a970 |
| xml_d2288af3 | * | file_c674350e4f2d | * | XML document rooted at androidx.constraintlayout.widget.ConstraintLayout | xml_d2288af3 |
| xml_5d32c4c0 | * | file_4b0844a08483 | * | XML document rooted at adaptive-icon | xml_5d32c4c0 |
| xml_b1a2ac5f | * | file_da8efe4d1e19 | * | XML document rooted at adaptive-icon | xml_b1a2ac5f |
| xml_bc554aaf | * | file_5d847763cda4 | * | XML document rooted at resources | xml_bc554aaf |
| xml_78399ec5 | * | file_4984ec937a8c | * | XML document rooted at resources | xml_78399ec5 |
| xml_07dabaf0 | * | file_b89866305456 | * | XML document rooted at resources | xml_07dabaf0 |
| xml_1bffa2e8 | * | file_8e1edbf5572c | * | XML document rooted at resources | xml_1bffa2e8 |
| xml_4b590d31 | * | file_6756ce37b279 | * | XML document rooted at resources | xml_4b590d31 |
| xml_9288c021 | * | file_aa9b05438f0f | * | XML document rooted at resources | xml_9288c021 |
| xml_5beabd29 | * | file_378a683d90f9 | * | XML document rooted at resources | xml_5beabd29 |
| xml_02e3e1e7 | * | file_7aa98525d194 | * | XML document rooted at resources | xml_02e3e1e7 |
| java_89a2383c | * | file_c15ec1586867 | * | Java method addition_isCorrect returns void | java_89a2383c |
| java_889fc2ea | * | file_c15ec1586867 | * | Java method assertEquals returns | java_889fc2ea |
| prop_37ed77ad | * | file_551fda06b04e | * | Java properties configuration with 5 keys | prop_37ed77ad |

> Lineage granularity note: Agent 1 did not provide explicit column_lineage for every mapping, so Agent 2 rendered table-level fallback rows with wildcard columns. Treat this as a handoff risk for code generation.

### 4.1 Transformation Step Catalog

| Step | Operation | Filters | Joins | Aggregations | Confidence | Evidence |
|---|---|---|---|---|---|---|
| xml_ac0bf379 | custom | _none_ | _none_ | _none_ | High | file_aaed2cb98095#L1-L590 |
| cobol_ac2aa00e | custom | _none_ | _none_ | _none_ | High | file_69754c7fc329#L83 |
| cobol_7ca0d7ed | custom | _none_ | _none_ | _none_ | High | file_0641d2b21d62#L137 |
| cobol_9af86bfd | custom | _none_ | _none_ | _none_ | High | file_0641d2b21d62#L153 |
| json_154bb8c3 | custom | _none_ | _none_ | _none_ | High | file_0da16a2794d0#L1-L21 |
| json_52a20953 | custom | _none_ | _none_ | _none_ | High | file_75db98a6498a#L1-L244 |
| xml_204622d2 | custom | _none_ | _none_ | _none_ | High | file_43e146e6c351#L1-L12 |
| xml_aabafa47 | custom | _none_ | _none_ | _none_ | High | file_5c264ff31df1#L1-L590 |
| json_6691124a | custom | _none_ | _none_ | _none_ | High | file_45553eeee8c0#L1-L38 |
| json_c9aad260 | custom | _none_ | _none_ | _none_ | High | file_0d429d53f3f1#L1-L48 |
| cobol_b04cf511 | custom | _none_ | _none_ | _none_ | High | file_cdecaf688c42#L69 |
| cobol_a380c9e2 | custom | _none_ | _none_ | _none_ | High | file_9e3a40d0080f#L37 |
| cobol_c9a2466a | custom | _none_ | _none_ | _none_ | High | file_62f2fb5baf46#L71 |
| cobol_b4a1aa97 | custom | _none_ | _none_ | _none_ | High | file_62f2fb5baf46#L74 |
| cobol_b7381bc6 | custom | _none_ | _none_ | _none_ | High | file_62f2fb5baf46#L260 |
| cobol_11e9ee2d | custom | _none_ | _none_ | _none_ | High | file_62f2fb5baf46#L266 |
| xml_b1ca5c67 | custom | _none_ | _none_ | _none_ | High | file_0126c2e524a3#L1-L12 |
| cobol_79acdb1e | custom | _none_ | _none_ | _none_ | High | file_f32fc1950167#L69 |
| cobol_fffc889c | custom | _none_ | _none_ | _none_ | High | file_f32fc1950167#L78 |
| cobol_7348e0c5 | custom | _none_ | _none_ | _none_ | High | file_d5b9feae3668#L45 |
| cobol_e30eac45 | custom | _none_ | _none_ | _none_ | High | file_d43701a21d9e#L69 |
| cobol_236350eb | custom | _none_ | _none_ | _none_ | High | file_d43701a21d9e#L78 |
| cobol_ee08754e | custom | _none_ | _none_ | _none_ | High | file_d43701a21d9e#L115 |
| cobol_f7fb4139 | custom | _none_ | _none_ | _none_ | High | file_0dc7745466a6#L46 |
| json_c103e54f | custom | _none_ | _none_ | _none_ | High | file_5bc4429ea585#L1-L28 |
| json_2364a79b | custom | _none_ | _none_ | _none_ | High | file_d5207aaea0d6#L1-L89 |
| json_85d8bb38 | custom | _none_ | _none_ | _none_ | High | file_cbf29e2fde4b#L1-L68 |
| json_8621710f | custom | _none_ | _none_ | _none_ | High | file_ad3c18030b35#L1-L93 |
| xml_92c3603f | custom | _none_ | _none_ | _none_ | High | file_d45aefb8fab3#L1-L12 |
| prop_e4511453 | custom | _none_ | _none_ | _none_ | High | file_4da1a01ec953#L1-L19 |
| xml_8db6d514 | custom | _none_ | _none_ | _none_ | High | file_f850ab41f03b#L1-L6 |
| xml_f511c969 | custom | _none_ | _none_ | _none_ | High | file_8ec828716542#L1-L20 |
| xml_ef8b807b | custom | _none_ | _none_ | _none_ | High | file_028891b03045#L1-L16 |
| xml_8001f982 | custom | _none_ | _none_ | _none_ | High | file_f2a858e6d2e8#L1-L6 |
| java_adb6e783 | custom | _none_ | _none_ | _none_ | High | file_92d2843a3587#L21 |
| xml_08db1251 | custom | _none_ | _none_ | _none_ | High | file_b868589c06c9#L1-L29 |
| java_ce622e6f | custom | _none_ | _none_ | _none_ | High | file_793feb1105d7#L11 |
| java_eeb36e12 | custom | _none_ | _none_ | _none_ | High | file_2a73b81f3629#L14 |
| java_f70151b8 | custom | _none_ | _none_ | _none_ | High | file_2a73b81f3629#L13-L14 |
| java_76e34b71 | custom | _none_ | _none_ | _none_ | High | file_2a73b81f3629#L18 |
| java_7d30922e | custom | _none_ | _none_ | _none_ | High | file_2a73b81f3629#L17-L18 |
| java_5f0fc0a7 | custom | _none_ | _none_ | _none_ | High | file_020ae1f45c65#L32 |
| java_002d34a1 | custom | _none_ | _none_ | _none_ | High | file_020ae1f45c65#L34 |
| java_deed4891 | custom | _none_ | _none_ | _none_ | High | file_020ae1f45c65#L54 |
| java_971efa5d | custom | _none_ | _none_ | _none_ | High | file_020ae1f45c65#L109 |
| java_e0ea5f38 | custom | _none_ | _none_ | _none_ | High | file_3dcb8943bad0#L34 |
| java_ae64a566 | custom | _none_ | _none_ | _none_ | High | file_3dcb8943bad0#L50 |
| java_5301d466 | custom | _none_ | _none_ | _none_ | High | file_3dcb8943bad0#L80 |
| java_73981c70 | custom | _none_ | _none_ | _none_ | High | file_3dcb8943bad0#L101 |
| java_dfa3ebe9 | custom | _none_ | _none_ | _none_ | High | file_94aa5d5a6aa9#L20 |
| java_f06bf8f4 | custom | _none_ | _none_ | _none_ | High | file_94aa5d5a6aa9#L24 |
| java_75363e08 | custom | _none_ | _none_ | _none_ | High | file_94aa5d5a6aa9#L31 |
| java_0b0dc24d | custom | _none_ | _none_ | _none_ | High | file_94aa5d5a6aa9#L35 |
| java_925970c5 | custom | _none_ | _none_ | _none_ | High | file_94aa5d5a6aa9#L40 |
| java_037a4bc2 | custom | _none_ | _none_ | _none_ | High | file_94aa5d5a6aa9#L46 |
| java_c45cd4d1 | custom | _none_ | _none_ | _none_ | High | file_c39d40e1a7d0#L8 |
| java_ae4675ee | custom | _none_ | _none_ | _none_ | High | file_c39d40e1a7d0#L12 |
| java_a78e019b | custom | _none_ | _none_ | _none_ | High | file_c39d40e1a7d0#L27 |
| java_c917aa5f | custom | _none_ | _none_ | _none_ | High | file_c39d40e1a7d0#L31 |
| java_b81ac393 | custom | _none_ | _none_ | _none_ | High | file_c39d40e1a7d0#L40 |
| java_5357229f | custom | _none_ | _none_ | _none_ | High | file_c39d40e1a7d0#L44 |
| java_92e19408 | custom | _none_ | _none_ | _none_ | High | file_3b180df6bbc7#L11 |
| java_962d5462 | custom | _none_ | _none_ | _none_ | High | file_3b180df6bbc7#L16 |
| java_e2506e0d | custom | _none_ | _none_ | _none_ | High | file_3b180df6bbc7#L20 |
| java_ed06cba1 | custom | _none_ | _none_ | _none_ | High | file_6d0ce50859a2#L11 |
| java_4e24ff6c | custom | _none_ | _none_ | _none_ | High | file_6d0ce50859a2#L16 |
| java_1648baee | custom | _none_ | _none_ | _none_ | High | file_6d0ce50859a2#L20 |
| java_6aba5850 | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L32 |
| java_78d78bb9 | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L48 |
| java_79015e2f | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L64 |
| java_88da5aaf | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L75 |
| java_9c4c794a | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L84 |
| java_3369c344 | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L89 |
| java_93f4228e | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L94 |
| java_26b5187a | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L104 |
| java_9d13db92 | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L115 |
| java_de51b046 | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L123 |
| java_f1f31651 | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L130 |
| java_4e9665ab | custom | _none_ | _none_ | _none_ | High | file_041e868ae8a4#L133 |
| java_62e265f3 | custom | _none_ | _none_ | _none_ | High | file_6e8508c1d587#L15 |
| java_7cb4a4c9 | custom | _none_ | _none_ | _none_ | High | file_6e8508c1d587#L21 |
| java_25f53d2e | custom | _none_ | _none_ | _none_ | High | file_6e8508c1d587#L28 |
| java_d25ce039 | custom | _none_ | _none_ | _none_ | High | file_6e8508c1d587#L33 |
| java_38f5efc9 | custom | _none_ | _none_ | _none_ | High | file_6e8508c1d587#L37 |
| java_3a958f0a | custom | _none_ | _none_ | _none_ | High | file_d0a496d52ea9#L14 |
| java_3c9d4c36 | custom | _none_ | _none_ | _none_ | High | file_d0a496d52ea9#L18 |
| java_c4b18f5b | custom | _none_ | _none_ | _none_ | High | file_d0a496d52ea9#L23 |
| java_83e14eff | custom | _none_ | _none_ | _none_ | High | file_d0a496d52ea9#L28 |
| java_bcfac3f1 | custom | _none_ | _none_ | _none_ | High | file_8b9179f8fb72#L18 |
| java_216ea2e1 | custom | _none_ | _none_ | _none_ | High | file_8b9179f8fb72#L22 |
| java_c45165d3 | custom | _none_ | _none_ | _none_ | High | file_8b9179f8fb72#L26 |
| java_cd9e54b1 | custom | _none_ | _none_ | _none_ | High | file_8b9179f8fb72#L30 |
| java_a18f2552 | custom | _none_ | _none_ | _none_ | High | file_8b9179f8fb72#L42 |
| java_e3229a38 | custom | _none_ | _none_ | _none_ | High | file_8b9179f8fb72#L53 |
| java_6384810f | custom | _none_ | _none_ | _none_ | High | file_8b9179f8fb72#L58 |
| java_fc458bdb | custom | _none_ | _none_ | _none_ | High | file_1ff12e0dbeb1#L19 |
| java_d072f866 | custom | _none_ | _none_ | _none_ | High | file_1ff12e0dbeb1#L23 |
| xml_716ba3f1 | custom | _none_ | _none_ | _none_ | High | file_c462496db2d6#L1-L170 |
| xml_9b84cd3b | custom | _none_ | _none_ | _none_ | High | file_59a560129b9e#L1-L30 |
| xml_762a8bc6 | custom | _none_ | _none_ | _none_ | High | file_37ce25a1eab0#L1-L38 |
| xml_573cf827 | custom | _none_ | _none_ | _none_ | High | file_e784a76ba667#L1-L69 |
| xml_4034a970 | custom | _none_ | _none_ | _none_ | High | file_b6fdbc27195a#L1-L69 |
| xml_d2288af3 | custom | _none_ | _none_ | _none_ | High | file_c674350e4f2d#L1-L76 |
| xml_5d32c4c0 | custom | _none_ | _none_ | _none_ | High | file_4b0844a08483#L1-L5 |
| xml_b1a2ac5f | custom | _none_ | _none_ | _none_ | High | file_da8efe4d1e19#L1-L5 |
| xml_bc554aaf | custom | _none_ | _none_ | _none_ | High | file_5d847763cda4#L1-L10 |
| xml_78399ec5 | custom | _none_ | _none_ | _none_ | High | file_4984ec937a8c#L1-L5 |
| xml_07dabaf0 | custom | _none_ | _none_ | _none_ | High | file_b89866305456#L1-L13 |
| xml_1bffa2e8 | custom | _none_ | _none_ | _none_ | High | file_8e1edbf5572c#L1-L16 |
| xml_4b590d31 | custom | _none_ | _none_ | _none_ | High | file_6756ce37b279#L1-L3 |
| xml_9288c021 | custom | _none_ | _none_ | _none_ | High | file_aa9b05438f0f#L1-L16 |
| xml_5beabd29 | custom | _none_ | _none_ | _none_ | High | file_378a683d90f9#L1-L3 |
| xml_02e3e1e7 | custom | _none_ | _none_ | _none_ | High | file_7aa98525d194#L1-L3 |
| java_89a2383c | custom | _none_ | _none_ | _none_ | High | file_c15ec1586867#L14 |
| java_889fc2ea | custom | _none_ | _none_ | _none_ | High | file_c15ec1586867#L15 |
| prop_37ed77ad | custom | _none_ | _none_ | _none_ | High | file_551fda06b04e#L1-L6 |

## 5. Transformation Logic (Pseudocode)

### xml_ac0bf379

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### cobol_ac2aa00e

```pseudocode
Invoke COBOL program GETBAL.
```
_Confidence: High_

### cobol_7ca0d7ed

```pseudocode
Perform COBOL read against FILE.
```
_Confidence: High_

### cobol_9af86bfd

```pseudocode
Perform COBOL read against FILE.
```
_Confidence: High_

### json_154bb8c3

```pseudocode
Read JSON configuration and expose keys/endpoints for migration analysis.
```
_Confidence: High_

### json_52a20953

```pseudocode
Read JSON configuration and expose keys/endpoints for migration analysis.
```
_Confidence: High_

### xml_204622d2

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_aabafa47

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### json_6691124a

```pseudocode
Read JSON configuration and expose keys/endpoints for migration analysis.
```
_Confidence: High_

### json_c9aad260

```pseudocode
Read JSON configuration and expose keys/endpoints for migration analysis.
```
_Confidence: High_

### cobol_b04cf511

```pseudocode
Perform COBOL read against FILE.
```
_Confidence: High_

### cobol_a380c9e2

```pseudocode
Invoke COBOL program UserVal.
```
_Confidence: High_

### cobol_c9a2466a

```pseudocode
Invoke COBOL program SSECUREP.
```
_Confidence: High_

### cobol_b4a1aa97

```pseudocode
Invoke COBOL program SSECUREP.
```
_Confidence: High_

### cobol_b7381bc6

```pseudocode
Perform COBOL write against the.
```
_Confidence: High_

### cobol_11e9ee2d

```pseudocode
Perform COBOL write against spswd01p.
```
_Confidence: High_

### xml_b1ca5c67

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### cobol_79acdb1e

```pseudocode
Perform COBOL read against request.
```
_Confidence: High_

### cobol_fffc889c

```pseudocode
Perform COBOL read against FILE.
```
_Confidence: High_

### cobol_7348e0c5

```pseudocode
Invoke COBOL program READADDR.
```
_Confidence: High_

### cobol_e30eac45

```pseudocode
Perform COBOL write against request.
```
_Confidence: High_

### cobol_236350eb

```pseudocode
Perform COBOL read against FILE.
```
_Confidence: High_

### cobol_ee08754e

```pseudocode
Perform COBOL rewrite against FILE.
```
_Confidence: High_

### cobol_f7fb4139

```pseudocode
Invoke COBOL program UPDTADDR.
```
_Confidence: High_

### json_c103e54f

```pseudocode
Read JSON configuration and expose keys/endpoints for migration analysis.
```
_Confidence: High_

### json_2364a79b

```pseudocode
Read JSON configuration and expose keys/endpoints for migration analysis.
```
_Confidence: High_

### json_85d8bb38

```pseudocode
Read JSON configuration and expose keys/endpoints for migration analysis.
```
_Confidence: High_

### json_8621710f

```pseudocode
Read JSON configuration and expose keys/endpoints for migration analysis.
```
_Confidence: High_

### xml_92c3603f

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### prop_e4511453

```pseudocode
Read Java properties configuration and expose key/value settings for migration analysis.
```
_Confidence: High_

### xml_8db6d514

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_f511c969

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_ef8b807b

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_8001f982

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### java_adb6e783

```pseudocode
Execute Java method useAppContext with parser-extracted signature metadata.
```
_Confidence: High_

### xml_08db1251

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### java_ce622e6f

```pseudocode
Execute Java method getClient with parser-extracted signature metadata.
```
_Confidence: High_

### java_eeb36e12

```pseudocode
Execute Java method getUsername with parser-extracted signature metadata.
```
_Confidence: High_

### java_f70151b8

```pseudocode
Expose POST endpoint cics/signon via Java method getUsername.
```
_Confidence: High_

### java_76e34b71

```pseudocode
Execute Java method getBalance with parser-extracted signature metadata.
```
_Confidence: High_

### java_7d30922e

```pseudocode
Expose POST endpoint cics/balnce via Java method getBalance.
```
_Confidence: High_

### java_5f0fc0a7

```pseudocode
Execute Java method onCreate with parser-extracted signature metadata.
```
_Confidence: High_

### java_002d34a1

```pseudocode
Execute Java method setContentView with parser-extracted signature metadata.
```
_Confidence: High_

### java_deed4891

```pseudocode
Execute Java method onResponse with parser-extracted signature metadata.
```
_Confidence: High_

### java_971efa5d

```pseudocode
Execute Java method onFailure with parser-extracted signature metadata.
```
_Confidence: High_

### java_e0ea5f38

```pseudocode
Execute Java method login with parser-extracted signature metadata.
```
_Confidence: High_

### java_ae64a566

```pseudocode
Execute Java method onResponse with parser-extracted signature metadata.
```
_Confidence: High_

### java_5301d466

```pseudocode
Execute Java method onFailure with parser-extracted signature metadata.
```
_Confidence: High_

### java_73981c70

```pseudocode
Execute Java method logout with parser-extracted signature metadata.
```
_Confidence: High_

### java_dfa3ebe9

```pseudocode
Execute Java method LoginRepository with parser-extracted signature metadata.
```
_Confidence: High_

### java_f06bf8f4

```pseudocode
Execute Java method getInstance with parser-extracted signature metadata.
```
_Confidence: High_

### java_75363e08

```pseudocode
Execute Java method isLoggedIn with parser-extracted signature metadata.
```
_Confidence: High_

### java_0b0dc24d

```pseudocode
Execute Java method logout with parser-extracted signature metadata.
```
_Confidence: High_

### java_925970c5

```pseudocode
Execute Java method setLoggedInUser with parser-extracted signature metadata.
```
_Confidence: High_

### java_037a4bc2

```pseudocode
Execute Java method login with parser-extracted signature metadata.
```
_Confidence: High_

### java_c45cd4d1

```pseudocode
Execute Java method Result with parser-extracted signature metadata.
```
_Confidence: High_

### java_ae4675ee

```pseudocode
Execute Java method toString with parser-extracted signature metadata.
```
_Confidence: High_

### java_a78e019b

```pseudocode
Execute Java method Success with parser-extracted signature metadata.
```
_Confidence: High_

### java_c917aa5f

```pseudocode
Execute Java method getData with parser-extracted signature metadata.
```
_Confidence: High_

### java_b81ac393

```pseudocode
Execute Java method Error with parser-extracted signature metadata.
```
_Confidence: High_

### java_5357229f

```pseudocode
Execute Java method getError with parser-extracted signature metadata.
```
_Confidence: High_

### java_92e19408

```pseudocode
Execute Java method LoggedInUser with parser-extracted signature metadata.
```
_Confidence: High_

### java_962d5462

```pseudocode
Execute Java method getUserId with parser-extracted signature metadata.
```
_Confidence: High_

### java_e2506e0d

```pseudocode
Execute Java method getDisplayName with parser-extracted signature metadata.
```
_Confidence: High_

### java_ed06cba1

```pseudocode
Execute Java method LoggedInUserView with parser-extracted signature metadata.
```
_Confidence: High_

### java_4e24ff6c

```pseudocode
Execute Java method getDisplayName with parser-extracted signature metadata.
```
_Confidence: High_

### java_1648baee

```pseudocode
Execute Java method getUid with parser-extracted signature metadata.
```
_Confidence: High_

### java_6aba5850

```pseudocode
Execute Java method onCreate with parser-extracted signature metadata.
```
_Confidence: High_

### java_78d78bb9

```pseudocode
Execute Java method onChanged with parser-extracted signature metadata.
```
_Confidence: High_

### java_79015e2f

```pseudocode
Execute Java method onChanged with parser-extracted signature metadata.
```
_Confidence: High_

### java_88da5aaf

```pseudocode
Execute Java method setResult with parser-extracted signature metadata.
```
_Confidence: High_

### java_9c4c794a

```pseudocode
Execute Java method beforeTextChanged with parser-extracted signature metadata.
```
_Confidence: High_

### java_3369c344

```pseudocode
Execute Java method onTextChanged with parser-extracted signature metadata.
```
_Confidence: High_

### java_93f4228e

```pseudocode
Execute Java method afterTextChanged with parser-extracted signature metadata.
```
_Confidence: High_

### java_26b5187a

```pseudocode
Execute Java method onEditorAction with parser-extracted signature metadata.
```
_Confidence: High_

### java_9d13db92

```pseudocode
Execute Java method onClick with parser-extracted signature metadata.
```
_Confidence: High_

### java_de51b046

```pseudocode
Execute Java method updateUiWithUser with parser-extracted signature metadata.
```
_Confidence: High_

### java_f1f31651

```pseudocode
Execute Java method startActivity with parser-extracted signature metadata.
```
_Confidence: High_

### java_4e9665ab

```pseudocode
Execute Java method showLoginFailed with parser-extracted signature metadata.
```
_Confidence: High_

### java_62e265f3

```pseudocode
Execute Java method LoginFormState with parser-extracted signature metadata.
```
_Confidence: High_

### java_7cb4a4c9

```pseudocode
Execute Java method LoginFormState with parser-extracted signature metadata.
```
_Confidence: High_

### java_25f53d2e

```pseudocode
Execute Java method getUsernameError with parser-extracted signature metadata.
```
_Confidence: High_

### java_d25ce039

```pseudocode
Execute Java method getPasswordError with parser-extracted signature metadata.
```
_Confidence: High_

### java_38f5efc9

```pseudocode
Execute Java method isDataValid with parser-extracted signature metadata.
```
_Confidence: High_

### java_3a958f0a

```pseudocode
Execute Java method LoginResult with parser-extracted signature metadata.
```
_Confidence: High_

### java_3c9d4c36

```pseudocode
Execute Java method LoginResult with parser-extracted signature metadata.
```
_Confidence: High_

### java_c4b18f5b

```pseudocode
Execute Java method getSuccess with parser-extracted signature metadata.
```
_Confidence: High_

### java_83e14eff

```pseudocode
Execute Java method getError with parser-extracted signature metadata.
```
_Confidence: High_

### java_bcfac3f1

```pseudocode
Execute Java method LoginViewModel with parser-extracted signature metadata.
```
_Confidence: High_

### java_216ea2e1

```pseudocode
Execute Java method getLoginFormState with parser-extracted signature metadata.
```
_Confidence: High_

### java_c45165d3

```pseudocode
Execute Java method getLoginResult with parser-extracted signature metadata.
```
_Confidence: High_

### java_cd9e54b1

```pseudocode
Execute Java method login with parser-extracted signature metadata.
```
_Confidence: High_

### java_a18f2552

```pseudocode
Execute Java method loginDataChanged with parser-extracted signature metadata.
```
_Confidence: High_

### java_e3229a38

```pseudocode
Execute Java method isUserNameValid with parser-extracted signature metadata.
```
_Confidence: High_

### java_6384810f

```pseudocode
Execute Java method isPasswordValid with parser-extracted signature metadata.
```
_Confidence: High_

### java_fc458bdb

```pseudocode
Execute Java method create with parser-extracted signature metadata.
```
_Confidence: High_

### java_d072f866

```pseudocode
Execute Java method IllegalArgumentException with parser-extracted signature metadata.
```
_Confidence: High_

### xml_716ba3f1

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_9b84cd3b

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_762a8bc6

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_573cf827

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_4034a970

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_d2288af3

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_5d32c4c0

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_b1a2ac5f

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_bc554aaf

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_78399ec5

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_07dabaf0

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_1bffa2e8

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_4b590d31

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_9288c021

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_5beabd29

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### xml_02e3e1e7

```pseudocode
Read XML document structure and expose elements/attributes for migration analysis.
```
_Confidence: High_

### java_89a2383c

```pseudocode
Execute Java method addition_isCorrect with parser-extracted signature metadata.
```
_Confidence: High_

### java_889fc2ea

```pseudocode
Execute Java method assertEquals with parser-extracted signature metadata.
```
_Confidence: High_

### prop_37ed77ad

```pseudocode
Read Java properties configuration and expose key/value settings for migration analysis.
```
_Confidence: High_

## 6. Error Handling Patterns

_None_

## 7. Known Data Quality Issues

_None_

### 7.1 Legacy Anti-Patterns and Target Design Implications

_None_

## 8. Confidence Summary

_None_

## 9. Traceability Matrix

| Generated Section | Generated Item | Triggered By Agent 1 Input | Source Reference | Confidence |
|---|---|---|---|---|
| 1.1 Source Inventory | src/Extracted_ED_Projects/ACCOUNTS/CICSWebServicesTemplate.xml | analysis_package.repository_manifest[] | file_aaed2cb98095 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/ACCOUNTS/cbl/DRIVER2.cbl | analysis_package.repository_manifest[] | file_69754c7fc329 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/ACCOUNTS/cbl/GETBAL.CBL | analysis_package.repository_manifest[] | file_0641d2b21d62 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/ACCOUNTS/copybook/REQBAL.cpy | analysis_package.repository_manifest[] | file_ffa9aebc3db2 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/ACCOUNTS/copybook/RESBAL.cpy | analysis_package.repository_manifest[] | file_495cdaaa09a3 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/ACCOUNTS/json/reqbal.json | analysis_package.repository_manifest[] | file_0da16a2794d0 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/ACCOUNTS/json/respbal.json | analysis_package.repository_manifest[] | file_75db98a6498a | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/ACCOUNTS/xml/JSONConfig.xml | analysis_package.repository_manifest[] | file_43e146e6c351 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/LoanCalculator/CalcLoan.cbl | analysis_package.repository_manifest[] | file_12ce84b351ad | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/CICSWebServicesTemplate.xml | analysis_package.repository_manifest[] | file_5c264ff31df1 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/request.json | analysis_package.repository_manifest[] | file_45553eeee8c0 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/response.json | analysis_package.repository_manifest[] | file_0d429d53f3f1 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/cbl/DBANK01P.CBL | analysis_package.repository_manifest[] | file_cdecaf688c42 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/cbl/DRIVER.cbl | analysis_package.repository_manifest[] | file_9e3a40d0080f | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/cbl/SPSWD01P.CBL | analysis_package.repository_manifest[] | file_62f2fb5baf46 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/cbl/SSECUREP.CBL | analysis_package.repository_manifest[] | file_e97928832aba | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/cbl/UserVal.cbl | analysis_package.repository_manifest[] | file_8b3cfc026039 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/CABENDD.cpy | analysis_package.repository_manifest[] | file_392c56ff650e | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/CBANKD01.cpy | analysis_package.repository_manifest[] | file_7ceee5ceaed9 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/CBANKDAT.cpy | analysis_package.repository_manifest[] | file_8ff36f81690b | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/CBANKVCS.cpy | analysis_package.repository_manifest[] | file_a32cfebfed13 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/CBANKX01.CPY | analysis_package.repository_manifest[] | file_16450e4cfc08 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/CPSWDD01.cpy | analysis_package.repository_manifest[] | file_034c78c22093 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/CPSWDX01.CPY | analysis_package.repository_manifest[] | file_380706ca6754 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/REQUEST.cpy | analysis_package.repository_manifest[] | file_df1706aa8a16 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/copybook/RESPONSE.cpy | analysis_package.repository_manifest[] | file_77adaf6793c2 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/SIGNON/xml/JSONConfig.xml | analysis_package.repository_manifest[] | file_0126c2e524a3 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/cbl/READADDR.cbl | analysis_package.repository_manifest[] | file_f32fc1950167 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/cbl/READDRVR.cbl | analysis_package.repository_manifest[] | file_d5b9feae3668 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/cbl/UPDTADDR.cbl | analysis_package.repository_manifest[] | file_d43701a21d9e | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/cbl/UPDTDRVR.cbl | analysis_package.repository_manifest[] | file_0dc7745466a6 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/copybook/CBANKD02.CPY | analysis_package.repository_manifest[] | file_1fdd6a424cc6 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/copybook/CBANKVCS.cpy | analysis_package.repository_manifest[] | file_d219f688ad7d | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/copybook/READREQ.cpy | analysis_package.repository_manifest[] | file_23f4260c48e3 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/copybook/READRESP.cpy | analysis_package.repository_manifest[] | file_870a9f0ee990 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/copybook/UPDTREQ.cpy | analysis_package.repository_manifest[] | file_d7ff4fbcb8d8 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/copybook/UPDTRESP.cpy | analysis_package.repository_manifest[] | file_385d8d3280d7 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/json/readreq.json | analysis_package.repository_manifest[] | file_5bc4429ea585 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/json/readresp.json | analysis_package.repository_manifest[] | file_d5207aaea0d6 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/json/updatereq.json | analysis_package.repository_manifest[] | file_cbf29e2fde4b | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/json/updateresp.json | analysis_package.repository_manifest[] | file_ad3c18030b35 | High |
| 1.1 Source Inventory | src/Extracted_ED_Projects/UPDATE/xml/JSONConfig.xml | analysis_package.repository_manifest[] | file_d45aefb8fab3 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/gradle.properties | analysis_package.repository_manifest[] | file_4da1a01ec953 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/gradlew.bat | analysis_package.repository_manifest[] | file_08d2b1ac78a0 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/.idea/compiler.xml | analysis_package.repository_manifest[] | file_f850ab41f03b | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/.idea/gradle.xml | analysis_package.repository_manifest[] | file_8ec828716542 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/.idea/misc.xml | analysis_package.repository_manifest[] | file_028891b03045 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/.idea/vcs.xml | analysis_package.repository_manifest[] | file_f2a858e6d2e8 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/androidTest/java/com/example/accountbalanceui/ExampleInstrumentedTest.java | analysis_package.repository_manifest[] | file_92d2843a3587 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/AndroidManifest.xml | analysis_package.repository_manifest[] | file_b868589c06c9 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiClient.java | analysis_package.repository_manifest[] | file_793feb1105d7 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ApiInterface.java | analysis_package.repository_manifest[] | file_2a73b81f3629 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/BalanceActivity.java | analysis_package.repository_manifest[] | file_020ae1f45c65 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginDataSource.java | analysis_package.repository_manifest[] | file_3dcb8943bad0 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/LoginRepository.java | analysis_package.repository_manifest[] | file_94aa5d5a6aa9 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/Result.java | analysis_package.repository_manifest[] | file_c39d40e1a7d0 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/data/model/LoggedInUser.java | analysis_package.repository_manifest[] | file_3b180df6bbc7 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoggedInUserView.java | analysis_package.repository_manifest[] | file_6d0ce50859a2 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginActivity.java | analysis_package.repository_manifest[] | file_041e868ae8a4 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginFormState.java | analysis_package.repository_manifest[] | file_6e8508c1d587 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginResult.java | analysis_package.repository_manifest[] | file_d0a496d52ea9 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModel.java | analysis_package.repository_manifest[] | file_8b9179f8fb72 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/java/com/example/accountbalanceui/ui/login/LoginViewModelFactory.java | analysis_package.repository_manifest[] | file_1ff12e0dbeb1 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/drawable/ic_launcher_background.xml | analysis_package.repository_manifest[] | file_c462496db2d6 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/drawable-v24/ic_launcher_foreground.xml | analysis_package.repository_manifest[] | file_59a560129b9e | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/layout/activity_balance.xml | analysis_package.repository_manifest[] | file_37ce25a1eab0 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/layout/activity_login.xml | analysis_package.repository_manifest[] | file_e784a76ba667 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/layout-w1240dp/activity_login.xml | analysis_package.repository_manifest[] | file_b6fdbc27195a | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/layout-w936dp/activity_login.xml | analysis_package.repository_manifest[] | file_c674350e4f2d | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml | analysis_package.repository_manifest[] | file_4b0844a08483 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/mipmap-anydpi-v26/ic_launcher_round.xml | analysis_package.repository_manifest[] | file_da8efe4d1e19 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/values/colors.xml | analysis_package.repository_manifest[] | file_5d847763cda4 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/values/dimens.xml | analysis_package.repository_manifest[] | file_4984ec937a8c | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/values/strings.xml | analysis_package.repository_manifest[] | file_b89866305456 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/values/themes.xml | analysis_package.repository_manifest[] | file_8e1edbf5572c | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/values-land/dimens.xml | analysis_package.repository_manifest[] | file_6756ce37b279 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/values-night/themes.xml | analysis_package.repository_manifest[] | file_aa9b05438f0f | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/values-w1240dp/dimens.xml | analysis_package.repository_manifest[] | file_378a683d90f9 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/main/res/values-w600dp/dimens.xml | analysis_package.repository_manifest[] | file_7aa98525d194 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/app/src/test/java/com/example/accountbalanceui/ExampleUnitTest.java | analysis_package.repository_manifest[] | file_c15ec1586867 | High |
| 1.1 Source Inventory | src/modern_UI/AccountBalanceUI/gradle/wrapper/gradle-wrapper.properties | analysis_package.repository_manifest[] | file_551fda06b04e | High |
| 1.1 Source Inventory | src/modern_UI/LoanCalculatorUI/config.py | analysis_package.repository_manifest[] | file_2ced07c07f4d | High |
| 1.1 Source Inventory | src/modern_UI/LoanCalculatorUI/run_gnu.py | analysis_package.repository_manifest[] | file_7a4a51003cf2 | High |
| 1.1 Source Inventory | src/modern_UI/LoanCalculatorUI/run_mf.py | analysis_package.repository_manifest[] | file_7f67f071876d | High |
| 3. Schema Definitions | CUST-ID | analysis_package.schema_catalog[] | _n/a_ | High |
| 3. Schema Definitions | BALANCE-OUT | analysis_package.schema_catalog[] | _n/a_ | High |
| 3. Schema Definitions | BRE-INP-INPUT-STRUCTURE | analysis_package.schema_catalog[] | _n/a_ | High |
| 3. Schema Definitions | BRE-OUT-OUTPUT-STRUCTURE | analysis_package.schema_catalog[] | _n/a_ | High |
| 2. Execution Order & Dependencies | 1. java_c4b18f5b | analysis_package.transformation_metadata[] | file_d0a496d52ea9#L23 | High |
| 2. Execution Order & Dependencies | 2. cobol_c9a2466a | analysis_package.transformation_metadata[] | file_62f2fb5baf46#L71 | High |
| 2. Execution Order & Dependencies | 3. java_93f4228e | analysis_package.transformation_metadata[] | file_041e868ae8a4#L94 | High |
| 2. Execution Order & Dependencies | 4. java_c45165d3 | analysis_package.transformation_metadata[] | file_8b9179f8fb72#L26 | High |
| 2. Execution Order & Dependencies | 5. java_eeb36e12 | analysis_package.transformation_metadata[] | file_2a73b81f3629#L14 | High |
| 2. Execution Order & Dependencies | 6. cobol_f7fb4139 | analysis_package.transformation_metadata[] | file_0dc7745466a6#L46 | High |
| 2. Execution Order & Dependencies | 7. cobol_11e9ee2d | analysis_package.transformation_metadata[] | file_62f2fb5baf46#L266 | High |
| 2. Execution Order & Dependencies | 8. java_bcfac3f1 | analysis_package.transformation_metadata[] | file_8b9179f8fb72#L18 | High |
| 2. Execution Order & Dependencies | 9. json_6691124a | analysis_package.transformation_metadata[] | file_45553eeee8c0#L1-L38 | High |
| 2. Execution Order & Dependencies | 10. java_ed06cba1 | analysis_package.transformation_metadata[] | file_6d0ce50859a2#L11 | High |
| 2. Execution Order & Dependencies | 11. xml_4034a970 | analysis_package.transformation_metadata[] | file_b6fdbc27195a#L1-L69 | High |
| 2. Execution Order & Dependencies | 12. java_0b0dc24d | analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L35 | High |
| 2. Execution Order & Dependencies | 13. java_83e14eff | analysis_package.transformation_metadata[] | file_d0a496d52ea9#L28 | High |
| 2. Execution Order & Dependencies | 14. xml_92c3603f | analysis_package.transformation_metadata[] | file_d45aefb8fab3#L1-L12 | High |
| 2. Execution Order & Dependencies | 15. cobol_e30eac45 | analysis_package.transformation_metadata[] | file_d43701a21d9e#L69 | High |
| 2. Execution Order & Dependencies | 16. java_75363e08 | analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L31 | High |
| 2. Execution Order & Dependencies | 17. java_ae64a566 | analysis_package.transformation_metadata[] | file_3dcb8943bad0#L50 | High |
| 2. Execution Order & Dependencies | 18. xml_762a8bc6 | analysis_package.transformation_metadata[] | file_37ce25a1eab0#L1-L38 | High |
| 2. Execution Order & Dependencies | 19. java_9c4c794a | analysis_package.transformation_metadata[] | file_041e868ae8a4#L84 | High |
| 2. Execution Order & Dependencies | 20. java_cd9e54b1 | analysis_package.transformation_metadata[] | file_8b9179f8fb72#L30 | High |
| 2. Execution Order & Dependencies | 21. xml_b1ca5c67 | analysis_package.transformation_metadata[] | file_0126c2e524a3#L1-L12 | High |
| 2. Execution Order & Dependencies | 22. java_216ea2e1 | analysis_package.transformation_metadata[] | file_8b9179f8fb72#L22 | High |
| 2. Execution Order & Dependencies | 23. prop_37ed77ad | analysis_package.transformation_metadata[] | file_551fda06b04e#L1-L6 | High |
| 2. Execution Order & Dependencies | 24. xml_8001f982 | analysis_package.transformation_metadata[] | file_f2a858e6d2e8#L1-L6 | High |
| 2. Execution Order & Dependencies | 25. xml_aabafa47 | analysis_package.transformation_metadata[] | file_5c264ff31df1#L1-L590 | High |
| 2. Execution Order & Dependencies | 26. java_f06bf8f4 | analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L24 | High |
| 2. Execution Order & Dependencies | 27. java_971efa5d | analysis_package.transformation_metadata[] | file_020ae1f45c65#L109 | High |
| 2. Execution Order & Dependencies | 28. java_e2506e0d | analysis_package.transformation_metadata[] | file_3b180df6bbc7#L20 | High |
| 2. Execution Order & Dependencies | 29. java_d25ce039 | analysis_package.transformation_metadata[] | file_6e8508c1d587#L33 | High |
| 2. Execution Order & Dependencies | 30. json_2364a79b | analysis_package.transformation_metadata[] | file_d5207aaea0d6#L1-L89 | High |
| 2. Execution Order & Dependencies | 31. xml_bc554aaf | analysis_package.transformation_metadata[] | file_5d847763cda4#L1-L10 | High |
| 2. Execution Order & Dependencies | 32. json_c103e54f | analysis_package.transformation_metadata[] | file_5bc4429ea585#L1-L28 | High |

_Traceability note: 432 additional technical traceability rows are available in metadata_sidecar.json._

## 10. Agent 3 Handoff Notes

| Topic | Instruction |
|---|---|
| Scale profile | Scale profile is incomplete; HITL/orchestrator must provide row volume, runtime, SLA, frequency, and concurrency before Agent 3 target sizing. |
| Target context | Target platform and/or retention policy are incomplete; HITL should confirm these before future-state architecture. |
| PII/security | Tables with PII columns must drive masking, IAM, and governance choices. |
| Redesign candidates | High/Medium anti-patterns should be redesigned, not directly translated. |
| Lineage caveat | Wildcard lineage rows are suitable for business analysis and architecture risk assessment, but not direct code generation. |
| HITL dependency | Open questions and low-confidence items must be cleared by the orchestrator before forward engineering. |

