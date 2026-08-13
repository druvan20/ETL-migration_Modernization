# Functional Specification — COBOL-repo-005

**Pipeline ID:** COBOL-repo-005  
**Spec Version:** v1  
**Generated:** 2026-07-02 07:02 UTC by document_code_agent v0.1.0  
**Audience:** Business stakeholders, product owners, data governance

---

## 1. Business Purpose

**Pipeline name:** COBOL-repo-005

The business purpose of COBOL-repo-005 is to create a reliable, business-readable view of legacy application behavior for migration analysis and functional specification work, especially around how customer identifiers are used, how account balances are retrieved and formatted, how account records are selected and ordered, and how transaction presence is indicated.

COBOL-repo-005 is the pipeline name to use for this repository analysis and functional-spec handoff. It brings together information found across legacy COBOL programs, Java application components, and configuration files so stakeholders can discuss the same set of customer, account, sign-on, balance, and address-related behaviors using consistent terms.

The pipeline’s documented business focus is customer account balance retrieval and related customer interactions. Key vocabulary for later sections includes customer contact ID, account number, account description, balance, transaction indicator, account type order, and balance output area.

The available metadata does not identify specific business teams, system owners, or named downstream consumers. For that reason, primary consumers are not assigned in this summary.

### 1.1 Operating Profile

| Measure | Value |
|---|---|
| Schedule | _unknown_ |
| Average runtime | _unknown_ minutes |
| P99 runtime | _unknown_ minutes |
| SLA | _unknown_ minutes |
| Observed concurrency | _unknown_ |
| Field-level coverage | 100.0% |

### 1.2 Business Readiness Summary

| Signal | Detail |
|---|---|
| Readiness status | Pending HITL |
| Reason | Operational scale details are missing for target sizing. |
| Business analysis can use lineage and transformation narrative | Yes |
| Target sizing can proceed | No - operational scale details are missing |
| Architecture/code generation can proceed | No - approval or enrichment required |
| Missing operational inputs | frequency, avg_runtime_minutes, p99_runtime_minutes, sla_minutes, daily_row_volume, peak_row_volume, concurrency_observed |
| Missing target/retention inputs | target_cloud, target_runtime_preference, target_storage_preference, target_orchestrator_preference, raw_retention_days, curated_retention_days, archive_retention_days, purge_policy |

## 2. Data Flow Narrative

COBOL-repo-005 begins by reading repository and configuration material so the analysis has a shared foundation. The early steps expose directory server, service, project, manifest, and application settings that help stakeholders discuss the same customer, account, sign-on, balance, and address-related behaviors using consistent terms.

1. Reads a directory server repository document so its structure can support migration analysis.
2. Calls the legacy balance retrieval routine tied to customer account balance behavior.
3. Reads a legacy record source needed for account-related processing.
4. Reads another legacy record source needed for account-related processing.
5. Reads application configuration details for migration analysis.
6. Reads a larger application configuration document for migration analysis.
7. Reads a service configuration document used to describe application behavior.
8. Reads another directory server repository document so its structure can support migration analysis.
9. Reads application configuration details for migration analysis.
10. Reads additional application configuration details for migration analysis.
11. Reads a legacy record source needed for account-related processing.
12. Calls the legacy user validation routine used in sign-on behavior.
13. Calls the legacy sign-on security routine.
14. Calls the legacy sign-on security routine again as part of the captured behavior.
15. Writes legacy sign-on or security-related output for analysis.
16. Writes additional legacy sign-on or security-related output for analysis.
17. Reads a service configuration document used to describe application behavior.
18. Reads a legacy request record for customer interaction processing.
19. Reads a legacy record source following the request read.
20. Calls the legacy address retrieval routine.
21. Writes a legacy request record for customer interaction processing.
22. Reads a legacy record source after writing the request.
23. Updates an existing legacy record source as part of address-related behavior.
24. Calls the legacy address update routine.
25. Reads application configuration details for migration analysis.
26. Reads additional application configuration details for migration analysis.
27. Reads additional application configuration details for migration analysis.
28. Reads additional application configuration details for migration analysis.
29. Reads a service configuration document used to describe application behavior.
30. Reads application settings for migration analysis.
31. Reads a project configuration document.
32. Reads another project configuration document.
33. Reads another project configuration document.
34. Reads another project configuration document.
35. Checks an application context setting used by the captured application behavior.
36. Reads an application manifest document.
37. Prepares the application connection used to reach customer interaction services.
38. Defines the application action that asks for sign-on details.
39. Exposes the sign-on service used by the application.
40. Defines the application action that asks for account balance information.
41. Exposes the balance service used by the application.
42. Starts an application screen involved in the captured customer interaction.
43. Connects that screen to its visual layout.
44. Handles a successful response for the customer interaction screen.
45. Handles a failed response for the customer interaction screen.
46. Starts the application sign-on process.
47. Handles a successful sign-on response.
48. Handles a failed sign-on response.
49. Ends the current sign-on session.
50. Creates the sign-on repository used by the application.
51. Retrieves the shared sign-on repository instance.
52. Checks whether a customer is currently signed on.
53. Ends the current sign-on session from the repository.
54. Stores the signed-on customer in the repository.
55. Runs sign-on through the repository.
56. Defines a general result wrapper for application outcomes.
57. Formats a result for display or logging.
58. Defines a successful application outcome.
59. Retrieves the data from a successful outcome.
60. Defines an error application outcome.
61. Retrieves the error details from an unsuccessful outcome.
62. Creates the signed-on customer representation.
63. Retrieves the signed-on customer identifier.
64. Retrieves the signed-on customer display name.
65. Creates the signed-on customer view used by the application.
66. Retrieves the display name for the signed-on customer view.
67. Retrieves the customer identifier for the signed-on customer view.
68. Starts the sign-on screen.
69. Responds when sign-on screen information changes.
70. Responds again when sign-on screen information changes.
71. Sets the sign-on screen result.
72. Handles the state before sign-on text changes.
73. Handles the state while sign-on text changes.
74. Handles the state after sign-on text changes.
75. Handles a sign-on action from the keyboard or input control.
76. Handles a sign-on button or click action.
77. Updates the application display after a successful sign-on.
78. Moves the customer into the next application activity after sign-on.
79. Shows a sign-on failure message.
80. Creates the sign-on form state used to validate customer input.

## 3. Data Flow Diagrams

### Flowchart Diagram

```mermaid
flowchart LR
  file_aaed2cb98095 --> xml_ac0bf379
  file_69754c7fc329 --> cobol_ac2aa00e
  file_0641d2b21d62 --> cobol_7ca0d7ed
  file_0641d2b21d62 --> cobol_9af86bfd
  file_0da16a2794d0 --> json_154bb8c3
  file_75db98a6498a --> json_52a20953
  file_43e146e6c351 --> xml_204622d2
  file_5c264ff31df1 --> xml_aabafa47
  file_45553eeee8c0 --> json_6691124a
  file_0d429d53f3f1 --> json_c9aad260
  file_cdecaf688c42 --> cobol_b04cf511
  file_9e3a40d0080f --> cobol_a380c9e2
  file_62f2fb5baf46 --> cobol_c9a2466a
  file_62f2fb5baf46 --> cobol_b4a1aa97
  file_62f2fb5baf46 --> cobol_b7381bc6
  file_62f2fb5baf46 --> cobol_11e9ee2d
  file_0126c2e524a3 --> xml_b1ca5c67
  file_f32fc1950167 --> cobol_79acdb1e
  file_f32fc1950167 --> cobol_fffc889c
  file_d5b9feae3668 --> cobol_7348e0c5
  file_d43701a21d9e --> cobol_e30eac45
  file_d43701a21d9e --> cobol_236350eb
  file_d43701a21d9e --> cobol_ee08754e
  file_0dc7745466a6 --> cobol_f7fb4139
  file_5bc4429ea585 --> json_c103e54f
  file_d5207aaea0d6 --> json_2364a79b
  file_cbf29e2fde4b --> json_85d8bb38
  file_ad3c18030b35 --> json_8621710f
  file_d45aefb8fab3 --> xml_92c3603f
  file_4da1a01ec953 --> prop_e4511453
  file_f850ab41f03b --> xml_8db6d514
  file_8ec828716542 --> xml_f511c969
  file_028891b03045 --> xml_ef8b807b
  file_f2a858e6d2e8 --> xml_8001f982
  file_92d2843a3587 --> java_adb6e783
  file_b868589c06c9 --> xml_08db1251
  file_793feb1105d7 --> java_ce622e6f
  file_2a73b81f3629 --> java_eeb36e12
  file_2a73b81f3629 --> java_f70151b8
  file_2a73b81f3629 --> java_76e34b71
  file_2a73b81f3629 --> java_7d30922e
  file_020ae1f45c65 --> java_5f0fc0a7
  file_020ae1f45c65 --> java_002d34a1
  file_020ae1f45c65 --> java_deed4891
  file_020ae1f45c65 --> java_971efa5d
  file_3dcb8943bad0 --> java_e0ea5f38
  file_3dcb8943bad0 --> java_ae64a566
  file_3dcb8943bad0 --> java_5301d466
  file_3dcb8943bad0 --> java_73981c70
  file_94aa5d5a6aa9 --> java_dfa3ebe9
  file_94aa5d5a6aa9 --> java_f06bf8f4
  file_94aa5d5a6aa9 --> java_75363e08
  file_94aa5d5a6aa9 --> java_0b0dc24d
  file_94aa5d5a6aa9 --> java_925970c5
  file_94aa5d5a6aa9 --> java_037a4bc2
  file_c39d40e1a7d0 --> java_c45cd4d1
  file_c39d40e1a7d0 --> java_ae4675ee
  file_c39d40e1a7d0 --> java_a78e019b
  file_c39d40e1a7d0 --> java_c917aa5f
  file_c39d40e1a7d0 --> java_b81ac393
  file_c39d40e1a7d0 --> java_5357229f
  file_3b180df6bbc7 --> java_92e19408
  file_3b180df6bbc7 --> java_962d5462
  file_3b180df6bbc7 --> java_e2506e0d
  file_6d0ce50859a2 --> java_ed06cba1
  file_6d0ce50859a2 --> java_4e24ff6c
  file_6d0ce50859a2 --> java_1648baee
  file_041e868ae8a4 --> java_6aba5850
  file_041e868ae8a4 --> java_78d78bb9
  file_041e868ae8a4 --> java_79015e2f
  file_041e868ae8a4 --> java_88da5aaf
  file_041e868ae8a4 --> java_9c4c794a
  file_041e868ae8a4 --> java_3369c344
  file_041e868ae8a4 --> java_93f4228e
  file_041e868ae8a4 --> java_26b5187a
  file_041e868ae8a4 --> java_9d13db92
  file_041e868ae8a4 --> java_de51b046
  file_041e868ae8a4 --> java_f1f31651
  file_041e868ae8a4 --> java_4e9665ab
  file_6e8508c1d587 --> java_62e265f3
  file_6e8508c1d587 --> java_7cb4a4c9
  file_6e8508c1d587 --> java_25f53d2e
  file_6e8508c1d587 --> java_d25ce039
  file_6e8508c1d587 --> java_38f5efc9
  file_d0a496d52ea9 --> java_3a958f0a
  file_d0a496d52ea9 --> java_3c9d4c36
  file_d0a496d52ea9 --> java_c4b18f5b
  file_d0a496d52ea9 --> java_83e14eff
  file_8b9179f8fb72 --> java_bcfac3f1
  file_8b9179f8fb72 --> java_216ea2e1
  file_8b9179f8fb72 --> java_c45165d3
  file_8b9179f8fb72 --> java_cd9e54b1
  file_8b9179f8fb72 --> java_a18f2552
  file_8b9179f8fb72 --> java_e3229a38
  file_8b9179f8fb72 --> java_6384810f
  file_1ff12e0dbeb1 --> java_fc458bdb
  file_1ff12e0dbeb1 --> java_d072f866
  file_c462496db2d6 --> xml_716ba3f1
  file_59a560129b9e --> xml_9b84cd3b
  file_37ce25a1eab0 --> xml_762a8bc6
  file_e784a76ba667 --> xml_573cf827
  file_b6fdbc27195a --> xml_4034a970
  file_c674350e4f2d --> xml_d2288af3
  file_4b0844a08483 --> xml_5d32c4c0
  file_da8efe4d1e19 --> xml_b1a2ac5f
  file_5d847763cda4 --> xml_bc554aaf
  file_4984ec937a8c --> xml_78399ec5
  file_b89866305456 --> xml_07dabaf0
  file_8e1edbf5572c --> xml_1bffa2e8
  file_6756ce37b279 --> xml_4b590d31
  file_aa9b05438f0f --> xml_9288c021
  file_378a683d90f9 --> xml_5beabd29
  file_7aa98525d194 --> xml_02e3e1e7
  file_c15ec1586867 --> java_89a2383c
  file_c15ec1586867 --> java_889fc2ea
  file_551fda06b04e --> prop_37ed77ad
```

### Sequence Diagram

```mermaid
sequenceDiagram
  participant file_aaed2cb98095
  participant xml_ac0bf379
  participant file_69754c7fc329
  participant cobol_ac2aa00e
  participant file_0641d2b21d62
  participant cobol_7ca0d7ed
  participant cobol_9af86bfd
  participant file_0da16a2794d0
  participant json_154bb8c3
  participant file_75db98a6498a
  participant json_52a20953
  participant file_43e146e6c351
  participant xml_204622d2
  participant file_5c264ff31df1
  participant xml_aabafa47
  participant file_45553eeee8c0
  participant json_6691124a
  participant file_0d429d53f3f1
  participant json_c9aad260
  participant file_cdecaf688c42
  participant cobol_b04cf511
  participant file_9e3a40d0080f
  participant cobol_a380c9e2
  participant file_62f2fb5baf46
  participant cobol_c9a2466a
  participant cobol_b4a1aa97
  participant cobol_b7381bc6
  participant cobol_11e9ee2d
  participant file_0126c2e524a3
  participant xml_b1ca5c67
  participant file_f32fc1950167
  participant cobol_79acdb1e
  participant cobol_fffc889c
  participant file_d5b9feae3668
  participant cobol_7348e0c5
  participant file_d43701a21d9e
  participant cobol_e30eac45
  participant cobol_236350eb
  participant cobol_ee08754e
  participant file_0dc7745466a6
  participant cobol_f7fb4139
  participant file_5bc4429ea585
  participant json_c103e54f
  participant file_d5207aaea0d6
  participant json_2364a79b
  participant file_cbf29e2fde4b
  participant json_85d8bb38
  participant file_ad3c18030b35
  participant json_8621710f
  participant file_d45aefb8fab3
  participant xml_92c3603f
  participant file_4da1a01ec953
  participant prop_e4511453
  participant file_f850ab41f03b
  participant xml_8db6d514
  participant file_8ec828716542
  participant xml_f511c969
  participant file_028891b03045
  participant xml_ef8b807b
  participant file_f2a858e6d2e8
  participant xml_8001f982
  participant file_92d2843a3587
  participant java_adb6e783
  participant file_b868589c06c9
  participant xml_08db1251
  participant file_793feb1105d7
  participant java_ce622e6f
  participant file_2a73b81f3629
  participant java_eeb36e12
  participant java_f70151b8
  participant java_76e34b71
  participant java_7d30922e
  participant file_020ae1f45c65
  participant java_5f0fc0a7
  participant java_002d34a1
  participant java_deed4891
  participant java_971efa5d
  participant file_3dcb8943bad0
  participant java_e0ea5f38
  participant java_ae64a566
  participant java_5301d466
  participant java_73981c70
  participant file_94aa5d5a6aa9
  participant java_dfa3ebe9
  participant java_f06bf8f4
  participant java_75363e08
  participant java_0b0dc24d
  participant java_925970c5
  participant java_037a4bc2
  participant file_c39d40e1a7d0
  participant java_c45cd4d1
  participant java_ae4675ee
  participant java_a78e019b
  participant java_c917aa5f
  participant java_b81ac393
  participant java_5357229f
  participant file_3b180df6bbc7
  participant java_92e19408
  participant java_962d5462
  participant java_e2506e0d
  participant file_6d0ce50859a2
  participant java_ed06cba1
  participant java_4e24ff6c
  participant java_1648baee
  participant file_041e868ae8a4
  participant java_6aba5850
  participant java_78d78bb9
  participant java_79015e2f
  participant java_88da5aaf
  participant java_9c4c794a
  participant java_3369c344
  participant java_93f4228e
  participant java_26b5187a
  participant java_9d13db92
  participant java_de51b046
  participant java_f1f31651
  participant java_4e9665ab
  participant file_6e8508c1d587
  participant java_62e265f3
  participant java_7cb4a4c9
  participant java_25f53d2e
  participant java_d25ce039
  participant java_38f5efc9
  participant file_d0a496d52ea9
  participant java_3a958f0a
  participant java_3c9d4c36
  participant java_c4b18f5b
  participant java_83e14eff
  participant file_8b9179f8fb72
  participant java_bcfac3f1
  participant java_216ea2e1
  participant java_c45165d3
  participant java_cd9e54b1
  participant java_a18f2552
  participant java_e3229a38
  participant java_6384810f
  participant file_1ff12e0dbeb1
  participant java_fc458bdb
  participant java_d072f866
  participant file_c462496db2d6
  participant xml_716ba3f1
  participant file_59a560129b9e
  participant xml_9b84cd3b
  participant file_37ce25a1eab0
  participant xml_762a8bc6
  participant file_e784a76ba667
  participant xml_573cf827
  participant file_b6fdbc27195a
  participant xml_4034a970
  participant file_c674350e4f2d
  participant xml_d2288af3
  participant file_4b0844a08483
  participant xml_5d32c4c0
  participant file_da8efe4d1e19
  participant xml_b1a2ac5f
  participant file_5d847763cda4
  participant xml_bc554aaf
  participant file_4984ec937a8c
  participant xml_78399ec5
  participant file_b89866305456
  participant xml_07dabaf0
  participant file_8e1edbf5572c
  participant xml_1bffa2e8
  participant file_6756ce37b279
  participant xml_4b590d31
  participant file_aa9b05438f0f
  participant xml_9288c021
  participant file_378a683d90f9
  participant xml_5beabd29
  participant file_7aa98525d194
  participant xml_02e3e1e7
  participant file_c15ec1586867
  participant java_89a2383c
  participant java_889fc2ea
  participant file_551fda06b04e
  participant prop_37ed77ad
  file_aaed2cb98095->>xml_ac0bf379: provide source file
  file_69754c7fc329->>cobol_ac2aa00e: provide source file
  file_0641d2b21d62->>cobol_7ca0d7ed: provide source file
  file_0641d2b21d62->>cobol_9af86bfd: provide source file
  file_0da16a2794d0->>json_154bb8c3: provide source file
  file_75db98a6498a->>json_52a20953: provide source file
  file_43e146e6c351->>xml_204622d2: provide source file
  file_5c264ff31df1->>xml_aabafa47: provide source file
  file_45553eeee8c0->>json_6691124a: provide source file
  file_0d429d53f3f1->>json_c9aad260: provide source file
  file_cdecaf688c42->>cobol_b04cf511: provide source file
  file_9e3a40d0080f->>cobol_a380c9e2: provide source file
  file_62f2fb5baf46->>cobol_c9a2466a: provide source file
  file_62f2fb5baf46->>cobol_b4a1aa97: provide source file
  file_62f2fb5baf46->>cobol_b7381bc6: provide source file
  file_62f2fb5baf46->>cobol_11e9ee2d: provide source file
  file_0126c2e524a3->>xml_b1ca5c67: provide source file
  file_f32fc1950167->>cobol_79acdb1e: provide source file
  file_f32fc1950167->>cobol_fffc889c: provide source file
  file_d5b9feae3668->>cobol_7348e0c5: provide source file
  file_d43701a21d9e->>cobol_e30eac45: provide source file
  file_d43701a21d9e->>cobol_236350eb: provide source file
  file_d43701a21d9e->>cobol_ee08754e: provide source file
  file_0dc7745466a6->>cobol_f7fb4139: provide source file
  file_5bc4429ea585->>json_c103e54f: provide source file
  file_d5207aaea0d6->>json_2364a79b: provide source file
  file_cbf29e2fde4b->>json_85d8bb38: provide source file
  file_ad3c18030b35->>json_8621710f: provide source file
  file_d45aefb8fab3->>xml_92c3603f: provide source file
  file_4da1a01ec953->>prop_e4511453: provide source file
  file_f850ab41f03b->>xml_8db6d514: provide source file
  file_8ec828716542->>xml_f511c969: provide source file
  file_028891b03045->>xml_ef8b807b: provide source file
  file_f2a858e6d2e8->>xml_8001f982: provide source file
  file_92d2843a3587->>java_adb6e783: provide source file
  file_b868589c06c9->>xml_08db1251: provide source file
  file_793feb1105d7->>java_ce622e6f: provide source file
  file_2a73b81f3629->>java_eeb36e12: provide source file
  file_2a73b81f3629->>java_f70151b8: provide source file
  file_2a73b81f3629->>java_76e34b71: provide source file
  file_2a73b81f3629->>java_7d30922e: provide source file
  file_020ae1f45c65->>java_5f0fc0a7: provide source file
  file_020ae1f45c65->>java_002d34a1: provide source file
  file_020ae1f45c65->>java_deed4891: provide source file
  file_020ae1f45c65->>java_971efa5d: provide source file
  file_3dcb8943bad0->>java_e0ea5f38: provide source file
  file_3dcb8943bad0->>java_ae64a566: provide source file
  file_3dcb8943bad0->>java_5301d466: provide source file
  file_3dcb8943bad0->>java_73981c70: provide source file
  file_94aa5d5a6aa9->>java_dfa3ebe9: provide source file
  file_94aa5d5a6aa9->>java_f06bf8f4: provide source file
  file_94aa5d5a6aa9->>java_75363e08: provide source file
  file_94aa5d5a6aa9->>java_0b0dc24d: provide source file
  file_94aa5d5a6aa9->>java_925970c5: provide source file
  file_94aa5d5a6aa9->>java_037a4bc2: provide source file
  file_c39d40e1a7d0->>java_c45cd4d1: provide source file
  file_c39d40e1a7d0->>java_ae4675ee: provide source file
  file_c39d40e1a7d0->>java_a78e019b: provide source file
  file_c39d40e1a7d0->>java_c917aa5f: provide source file
  file_c39d40e1a7d0->>java_b81ac393: provide source file
  file_c39d40e1a7d0->>java_5357229f: provide source file
  file_3b180df6bbc7->>java_92e19408: provide source file
  file_3b180df6bbc7->>java_962d5462: provide source file
  file_3b180df6bbc7->>java_e2506e0d: provide source file
  file_6d0ce50859a2->>java_ed06cba1: provide source file
  file_6d0ce50859a2->>java_4e24ff6c: provide source file
  file_6d0ce50859a2->>java_1648baee: provide source file
  file_041e868ae8a4->>java_6aba5850: provide source file
  file_041e868ae8a4->>java_78d78bb9: provide source file
  file_041e868ae8a4->>java_79015e2f: provide source file
  file_041e868ae8a4->>java_88da5aaf: provide source file
  file_041e868ae8a4->>java_9c4c794a: provide source file
  file_041e868ae8a4->>java_3369c344: provide source file
  file_041e868ae8a4->>java_93f4228e: provide source file
  file_041e868ae8a4->>java_26b5187a: provide source file
  file_041e868ae8a4->>java_9d13db92: provide source file
  file_041e868ae8a4->>java_de51b046: provide source file
  file_041e868ae8a4->>java_f1f31651: provide source file
  file_041e868ae8a4->>java_4e9665ab: provide source file
  file_6e8508c1d587->>java_62e265f3: provide source file
  file_6e8508c1d587->>java_7cb4a4c9: provide source file
  file_6e8508c1d587->>java_25f53d2e: provide source file
  file_6e8508c1d587->>java_d25ce039: provide source file
  file_6e8508c1d587->>java_38f5efc9: provide source file
  file_d0a496d52ea9->>java_3a958f0a: provide source file
  file_d0a496d52ea9->>java_3c9d4c36: provide source file
  file_d0a496d52ea9->>java_c4b18f5b: provide source file
  file_d0a496d52ea9->>java_83e14eff: provide source file
  file_8b9179f8fb72->>java_bcfac3f1: provide source file
  file_8b9179f8fb72->>java_216ea2e1: provide source file
  file_8b9179f8fb72->>java_c45165d3: provide source file
  file_8b9179f8fb72->>java_cd9e54b1: provide source file
  file_8b9179f8fb72->>java_a18f2552: provide source file
  file_8b9179f8fb72->>java_e3229a38: provide source file
  file_8b9179f8fb72->>java_6384810f: provide source file
  file_1ff12e0dbeb1->>java_fc458bdb: provide source file
  file_1ff12e0dbeb1->>java_d072f866: provide source file
  file_c462496db2d6->>xml_716ba3f1: provide source file
  file_59a560129b9e->>xml_9b84cd3b: provide source file
  file_37ce25a1eab0->>xml_762a8bc6: provide source file
  file_e784a76ba667->>xml_573cf827: provide source file
  file_b6fdbc27195a->>xml_4034a970: provide source file
  file_c674350e4f2d->>xml_d2288af3: provide source file
  file_4b0844a08483->>xml_5d32c4c0: provide source file
  file_da8efe4d1e19->>xml_b1a2ac5f: provide source file
  file_5d847763cda4->>xml_bc554aaf: provide source file
  file_4984ec937a8c->>xml_78399ec5: provide source file
  file_b89866305456->>xml_07dabaf0: provide source file
  file_8e1edbf5572c->>xml_1bffa2e8: provide source file
  file_6756ce37b279->>xml_4b590d31: provide source file
  file_aa9b05438f0f->>xml_9288c021: provide source file
  file_378a683d90f9->>xml_5beabd29: provide source file
  file_7aa98525d194->>xml_02e3e1e7: provide source file
  file_c15ec1586867->>java_89a2383c: provide source file
  file_c15ec1586867->>java_889fc2ea: provide source file
  file_551fda06b04e->>prop_37ed77ad: provide source file
```

## 4. Glossary of Business Terms

| Term | Definition | Related Columns |
|---|---|---|
| Customer contact | A customer contact identifier used to match related account records. It appears to be a fixed-length value. | BRE-I-CD02I-CONTACT, BRE-O-CD02O-CONTACT |
| Contact details | A set of contact-related fields carried through the input and output structures. The schema shows multiple fixed-length text pieces, suggesting the contact information is split across several parts. | BRE-I-CD02I-CONTACT0, BRE-I-CD02I-CONTACT1, BRE-I-CD02I-CONTACT2, BRE-I-CD02I-CONTACT3, BRE-I-CD02I-CONTACT4, BRE-I-CD02I-CONTACT5, BRE-I-CD02I-CONTACT6, BRE-I-CD02I-CONTACT7, BRE-O-CD02O-CONTACT8, BRE-O-CD02O-CONTACT9, BRE-O-CD02O-CONTACT10, BRE-O-CD02O-CONTACT11, BRE-O-CD02O-CONTACT12, BRE-O-CD02O-CONTACT13, BRE-O-CD02O-CONTACT14, BRE-O-CD02O-CONTACT15, BRE-O-CD02O-CONTACT16, BRE-O-CD02O-CONTACT17 |
| Balance output area | The output area that can hold a limited number of account entries. The semantic findings indicate it supports six account entries. | BRE-O-CD02O-DATA |
| Account entry | A single account record displayed in the output area. Each entry is positioned using an account type and may include account details and balance information. | BRE-O-CD02O-DATA, BRE-O-CD02O-CONTACT, BRE-O-EIBRESP |
| Account type | A numeric category used to organize accounts in the order they are shown. The finding suggests the numeric value is used directly to choose the output position. | BRE-O-CD02O-DATA |
| Account description | A short text label that describes an account type. Missing descriptions are shown with a default placeholder. | BRE-O-CD02O-CONTACT15 |
| Account number | The account identifier associated with an account record. It is fixed at nine characters according to the semantic findings. | BRE-O-CD02O-CONTACT8, BRE-O-CD02O-CONTACT9, BRE-O-CD02O-CONTACT10 |
| Balance amount | The monetary amount associated with an account. The findings indicate balances use seven integer digits and two decimal places. | BRE-O-CD02O-CONTACT12, BRE-O-CD02O-CONTACT13 |
| Transaction indicator | A marker showing that an account has at least one transaction. The semantic findings indicate an asterisk is used for this purpose. | BRE-O-CD02O-CONTACT16 |
| Response code | A program response value returned from the balance retrieval step. It appears in the output structure as a numeric field. | BRE-O-EIBRESP |
| Go-back flag | A flag that indicates whether the program should stop or return control. It is stored as a numeric value. | RW-GOBACK-FLAG |
| Balance retrieval routine | A separately named routine used to fetch balance information during processing. | _none_ |
| Account browse process | The process that reads account records and continues until the output limit is reached or record status indicates the loop should end. | BRE-O-CD02O-DATA, BRE-O-EIBRESP |
| Requested contact match | The rule that keeps only account records whose contact or person identifier matches the requested contact identifier. | BRE-I-CD02I-CONTACT, BRE-O-CD02O-CONTACT |

## 5. Business Constraints

| ID | Rule ID | Description | Evidence | Priority | Evidence Status | Migration Note |
|---|---|---|---|---|---|---|
| BC-001 | br_05834a65 | The account type value must determine the output position in a fixed display order. | file_0641d2b21d62#L12600 | Medium | inferred | Preserve the fixed account-type ordering in the target platform using a clear business mapping from account type to display position. If the mapping is not fully confirmed, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-002 | br_1771a1ea | Customer contact identifiers must be limited to five characters. | file_69754c7fc329#L1600 | Medium | source_backed | Preserve the five-character identifier length in the target platform and validate incoming values accordingly. If this field is treated as sensitive personal data, apply classification, masking or tokenisation where required, plus access controls and auditability. If the intended business meaning is unclear, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-003 | br_2b002b57 | When an account-type description cannot be found, the output must use a fallback label. | file_0641d2b21d62#L14000 | Medium | source_backed | Preserve a defined fallback label for missing account-type descriptions in the target platform so the user still receives a clear status when lookup data is absent. The fallback wording should be confirmed by business owners because it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-004 | br_3dc8be7d | Dates must be represented as ten-character strings. | file_69754c7fc329#L6100 | Medium | source_backed | Preserve a ten-character date presentation or interchange format in the target platform and ensure formatting is consistent across outputs. If date content includes personal data, classify it appropriately and apply access controls and auditability where required. If the exact business format is not confirmed, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-005 | br_5578ecc3 | Account numbers must be limited to nine characters. | file_69754c7fc329#L5600 | Medium | source_backed | Preserve the nine-character account number length in the target platform and reject or reconcile values that do not fit the legacy format. If account numbers are treated as sensitive identifiers, apply classification, masking or tokenisation where required, plus access controls and auditability. If the legacy length is not confirmed as a business requirement, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-006 | br_5a237c89 | Account records must be excluded when the record contact or person identifier does not match the requested contact identifier. | file_0641d2b21d62#L11300 | High | source_backed | Preserve the match-based filtering so the target platform only returns accounts belonging to the requested contact. If the contact identifier is personal data, apply classification, masking or tokenisation where required, plus access controls and auditability. If the exact matching logic is uncertain, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-007 | br_7d70362b | Balances must support seven integer digits and two decimal places. | file_69754c7fc329#L6000 | High | source_backed | Preserve the required balance precision in the target platform so amounts remain consistent with the legacy output and downstream calculations. If the balance values are sensitive, ensure access controls and auditability are in place. If the precision needs are not fully confirmed, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-008 | br_8456ef17 | Account fetching must stop once the output slot count exceeds the available account capacity. | file_0641d2b21d62#L10200 | High | source_backed | Preserve the fixed output capacity in the target platform by stopping collection once the allowed number of account entries is reached. The target should fail safely rather than overflow the output area. If the exact capacity rule is ambiguous, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-009 | br_8b6ed00c | An asterisk must be used as the indicator that an account has at least one transaction. | file_0641d2b21d62#L15600 | Medium | source_backed | Preserve a clear transaction-present indicator in the target platform, but keep the marker logic configurable so the presentation standard can be maintained without changing business meaning. If the exact symbol is not confirmed by stakeholders, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-010 | br_8ff55f37 | Account descriptions must be limited to fifteen characters. | file_69754c7fc329#L5700 | Medium | source_backed | Preserve the fifteen-character description length in the target platform and handle longer values through truncation rules approved by the business. If the descriptions contain sensitive data, apply classification, masking or tokenisation where required, plus access controls and auditability. If the exact handling of overflow text is not confirmed, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-011 | br_caed6206 | Balance retrieval must be handled by a separately named balance routine. | file_69754c7fc329 | Medium | source_backed | Preserve the separation of balance retrieval into a dedicated target service or component so balance logic remains centralized and reusable. The target implementation should keep a clear dependency boundary and traceability to the balance source. If the replacement design is not settled, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-012 | br_e4a5c215 | Accounts must be presented in account-type order, regardless of the physical order of the source records. | file_0641d2b21d62#L11900 | Medium | source_backed | Preserve the business-facing account-type ordering in the target platform even if source data is stored differently. The ordering rule should be made explicit in the target transformation so users continue to see a consistent presentation sequence. If the order rules are not fully confirmed, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-013 | br_ebb8f0fd | No more than six account entries may be shown in the balance output area. | file_69754c7fc329#L5500 | High | source_backed | Preserve the six-entry display limit in the target platform so the output remains aligned to the intended screen or message layout. If more accounts exist, the target should use an approved overflow approach rather than exceed the display area. If the maximum is not fully confirmed, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-014 | br_f1dca3e2 | During account browsing, only normal or duplicate-key continuation responses are acceptable; all other responses must end the fetch loop. | file_0641d2b21d62#L11200 | High | source_backed | Preserve the safe continuation and stop conditions in the target platform so browsing ends when an unexpected response is encountered. The target should treat the approved continuation responses consistently and surface exceptions clearly. If the exact accepted-response set is not fully verified, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |
| BC-015 | br_f2d9e9bf | Transaction lookup must use a fixed key length of nine characters. | file_0641d2b21d62#L15100 | High | source_backed | Preserve the nine-character key length in the target platform so transaction lookups remain compatible with the legacy identifier structure. If the key includes sensitive account information, apply classification, masking or tokenisation where required, plus access controls and auditability. If the exact key structure is not fully confirmed, it requires orchestrator HITL/SME resolution before the target behaviour is finalised. |

### 5.1 Governance and Review Flags

| Signal | Detail |
|---|---|
| PII propagation | _none detected_ |
| Flagged business rules | 0 |
| Low-confidence business-review items | 0 |
| Open questions | 1118 |
| Scale profile status | Incomplete - HITL required |
| Target context status | Incomplete - HITL required |

## 6. Data Quality Risks (Business View)

No data-quality risks were identified in the supplied technical specification. This means there are no specific issues to highlight for business review based on the information provided.


### 6.1 Migration-Relevant Risk Register

_None_

## 7. Ownership & Compliance Context

- **Domain:** Banking customer account balance retrieval
- **Inferred owner:** _unknown_
- **Consumers (LLM-inferred):** _unknown_
- **Compliance:** _none supplied by Agent 1_

## 8. Open Questions for Stakeholder Review

- **oq_br_d3ff5d4e**: The CICS enterprise server is provisioned with 512 shared-memory pages and 3 service initiators.
- **oq_br_73656cae**: Trace table and local trace sizes are both hardcoded to 341.
- **oq_br_75db652b**: The server requests exactly 10 licenses.
- **oq_br_9a638e87**: Remote debugging is enabled while automatic start on system boot is disabled.
- **oq_br_820bec73**: The enabled runtime personality is CICS/MTO.
- **oq_br_d7493ee9**: Batch and IMS runtimes are explicitly disabled.
- **oq_br_721b09c1**: Mainframe JCL polling interval is set to 0.
- **oq_br_0209aead**: The JCL procedure library is hardcoded to SYS1.PROCLIB.
- **oq_br_bc575645**: IMS keypoint frequency is fixed at 64.
- **oq_br_56a1751a**: IMS database locked-resource timeout is fixed at 30.
- **oq_br_3bd2122f**: IMS transaction-manager MQ capacity is limited to 32 blocks and 2 buffers.
- **oq_br_59290580**: PL/I Java debugging is disabled.
- **oq_br_70094727**: The MTO system initialization table is named DEMOSIT.
- **oq_br_da0181f0**: The web upload area only allows mfdeploy.exe CGI and .txt, .car, or .wsdl upload files.
- **oq_br_f860cf85**: The deployment client only accepts compressed zip payloads.
- **oq_br_ba55f0a3**: Deployment traffic is routed to the Web Services and J2EE listener.
- **oq_br_9958f2e2**: The TN3270 listener is present but configured as stopped.
- **oq_br_554e29bf**: The service class is explicitly named as a Micro Focus CICS utility service.
- **oq_br_912e036f**: The JES service is identified by the common name 'JES'.
- **oq_br_fbadb04b**: The JES service has a hardcoded search order of 1.
- **oq_br_c6f56422**: The JES service is explicitly configured with status 'Available'.
- **oq_br_7933a389**: Logging is explicitly disabled for the service.
- **oq_br_9be1fa63**: The service is bound to a specific hardcoded listener UID.
- **oq_br_423fce7f**: The JES initiator is named 'INITALL'.
- **oq_br_9b4297ad**: The JES initiator class list is hardcoded to alphabetic and numeric job classes.
- **oq_br_42c8faa0**: The JES printer list is empty.
- **oq_br_53b00076**: The response layout is organized as account number, description, balance, date, and transaction indicator fields.
- **oq_br_08ff25aa**: This component is explicitly scoped to obtaining bank account balances, not general account data.
- **oq_br_5936960a**: A moved-entry flag uses the literal value '1' to represent true.
- **oq_br_22a7211f**: A moved-entry flag uses the literal value '0' to represent false.
- **oq_br_d0a2d36f**: The bank account alternate-index browse key is fixed at 5 characters.
- **oq_br_fd567f00**: The bank account type identifier is fixed at 1 character.
- **oq_br_7a957a32**: The bank transaction alternate-index browse key is fixed at 31 characters.
- **oq_br_4506b183**: A commented-out COMMAREA layout allowed between 1 and 4096 occurrences.
- **oq_br_87992d78**: The browse is hardwired to the file name 'BNKACC1', implying use of the first bank-account alternate index.
- **oq_br_59446d2f**: Blank account-info entries are treated as gaps to be compressed out of the output list.
- **oq_br_9c83a44a**: Account information entries that are all spaces are treated as empty slots and are skipped or overwritten during compression.
- **oq_br_0120d833**: Compression only scans up to WS-COUNT; entries beyond that count are not considered.
- **oq_br_9b5c03cd**: The returned communication area is copied starting at position 1.
- **oq_br_e372a56e**: The sixth output balance field is populated by copying the fifth balance field.
- **oq_br_33b71373**: Customer IDs are fixed to exactly 5 alphanumeric characters.
- **oq_br_64983b62**: The field named CUST-ID is treated as the customer identifier.
- **oq_br_d98b32a3**: The balance output layout is capped at six account information rows.
- **oq_br_82e55e77**: Contact identifiers are hardcoded as 5-character values.
- **oq_br_90017b0e**: Account numbers are hardcoded as 9-character values.
- **oq_br_6fe8c810**: Account descriptions are limited to 15 characters.
- **oq_br_6bb70c6e**: Balances are stored for output as 9-character display fields rather than numeric fields.
- **oq_br_326d4872**: Dates are represented as 10-character text fields.
- **oq_br_dda4f1b8**: Transaction indicators are restricted to a single character.
- **oq_br_a2f96bdc**: A commented-out redefine would treat balance text as a signed numeric value with 7 integer digits and 2 decimals.
- **oq_br_c01441a1**: A commented-out special balance redefine for the sixth row uses an explicit minus-capable display format.
- **oq_br_3c7a5824**: The OUT03I prefix marks inbound data for this structure, with contact ID as the input key.
- **oq_br_c3bfa641**: Customer identifiers are constrained to a maximum length of 5 characters.
- **oq_br_f9f4de98**: The field name CUST_ID indicates the value is treated as a customer identifier.
- **oq_br_c9ec73d4**: The object/resource is named balnce, implying a legacy balance-related entity or API despite the misspelling.
- **oq_br_601ee210**: Contact identifiers are limited to 5 characters.
- **oq_br_5c2cbbf4**: The response may contain at most 6 account records.
- **oq_br_3b1bb171**: The account-record array is allowed to be empty.
- **oq_br_7d755886**: Account numbers are limited to 9 characters.
- **oq_br_6497186b**: Account descriptions are limited to 15 characters.
- **oq_br_0333b986**: Account balances are limited to 9 characters.
- **oq_br_bd2cc679**: Date values are limited to 10 characters.
- **oq_br_e7a038aa**: Transaction indicators are limited to a single character.
- **oq_br_7318969a**: The legacy flat output uses numbered account fields, including ACC1 through ACC6-style slots.
- **oq_br_594fb1bf**: The OUT03I prefix identifies input data fields.
- **oq_br_417830a5**: The OUT03O prefix identifies output data fields.
- **oq_br_dd1a3f4c**: The JVM server value is hardcoded to the sentinel name "notUsed", implying this pipeline does not use a JVM server.
- **oq_br_56302529**: The repository value is hardcoded to the sentinel name "notUsed", implying no repository lookup is intended.
- **oq_br_b5ee77d0**: The application handler class is hardcoded to "notUsed", implying custom application-handler logic is disabled.
- **oq_br_ba815ad7**: Input success is encoded as the literal status value '0'.
- **oq_br_9d9176b3**: Input failure is encoded as the literal status value '1'.
- **oq_br_8e6f760e**: The return flag is considered on only when it contains the literal value '1'.
- **oq_br_f45d6fee**: A blank return message means there is no return message.
- **oq_br_f768bb43**: A program-function-key value of '0' means the key is valid.
- **oq_br_0b90dafa**: A program-function-key value of '1' means the key is invalid.
- **oq_br_897c91c8**: The rate-period counter is limited to a single digit.
- **oq_br_b6e353a5**: Loan amount input is limited to seven characters.
- **oq_br_8b2723ce**: Interest rate is represented as a percentage in xxxvxxx format.
- **oq_br_b18c5c5d**: Loan term input is limited to five characters.
- **oq_br_738affb3**: Payment output is limited to nine characters.
- **oq_br_b68e3e86**: Loan interest is stored with eight fractional digits of precision.
- **oq_br_c2e8ac5c**: A bank-data working-storage structure is commented out and therefore excluded from this calculation program.
- **oq_br_deea1aa6**: The program previously copied the CICS communication area into the working bank data area, but that logic is now disabled.
- **oq_br_628ff108**: Interest rate input is divided by 100 before use, implying rates are supplied as whole percentages rather than decimals.
- **oq_br_0ca2a65a**: Annual interest is divided by 12 to derive a monthly interest rate.
- **oq_br_8896369d**: The amount validation routine explicitly includes a right-justify step.
- **oq_br_6a4a891e**: Blank amount input is rejected during validation.
- **oq_br_f1f77179**: The seventh character of the amount field is inspected to determine whether the amount needs adjustment.
- **oq_br_5b84cf54**: Only the first six characters of the amount field are moved into a temporary field during amount normalization.
- **oq_br_edd9dc06**: Amount input is mandatory; blank or LOW-VALUES amounts are rejected.
- **oq_br_992f0058**: Amount values are treated as a fixed 7-character field and right-justified when position 7 is blank or LOW-VALUE.
- **oq_br_2ef054bc**: Only the first 6 characters of the amount are shifted into positions 2 through 7 during right-justification.
- **oq_br_ae83a618**: Amount input must be numeric; non-numeric values are rejected.
- **oq_br_6ef731fa**: Amount must be non-zero; zero-value amounts are rejected.
- **oq_br_e20b9a9f**: Interest rate input is expected in the user-facing format 999.999.
- **oq_br_b6ade507**: Rate values are treated as a fixed 7-character field and right-justified when position 7 is blank or LOW-VALUE.
- **oq_br_11115a53**: Only the first 6 characters of the rate are shifted into positions 2 through 7 during right-justification.
- **oq_br_8745bcd6**: A decimal point in rate position 1 is accepted as a valid .xxxxxx rate format.
- **oq_br_6d309c9c**: A decimal point in rate position 4 is accepted as a valid xxx.xxx rate format.
- **oq_br_e902aa07**: A decimal point in rate position 7 is accepted as a valid xxxxxx. rate format.
- **oq_br_0dcec759**: Interest-rate input must contain exactly one decimal point after parsing allowed formats.
- **oq_br_2d7f3212**: Interest rates are limited to three decimal places; any digits beyond the third decimal must be zero.
- **oq_br_6e7dd9ac**: Interest rate must be greater than 0%.
- **oq_br_79cbdbcc**: Interest rate must be less than 100%.
- **oq_br_e4a11fab**: Blank or low-value term input is rejected before numeric validation.
- **oq_br_1453d810**: Term input is treated as a fixed 5-character field and shifted right until character position 5 is populated.
- **oq_br_35907e6d**: Loan term cannot be zero months.
- **oq_br_0010c3be**: Loan term cannot exceed 1200 months, equivalent to 100 years.
- **oq_br_0e3ad357**: A term validation failure is treated as an input error.
- **oq_br_a34393f2**: The CICS enterprise server uses a fixed shared memory allocation of 512 pages.
- **oq_br_b390c44a**: Trace table and local trace sizes are hardcoded to 341.
- **oq_br_c1f5f20b**: The server requests exactly 10 licenses.
- **oq_br_64a329c9**: Trace maximum size is set to 0.
- **oq_br_9fb6d2fa**: Batch and IMS capabilities are explicitly disabled using 0 flags.
- **oq_br_0712cb71**: IMS locked database resources time out after 30 units.
- **oq_br_434bf409**: IMS keypoint frequency is fixed at 64.
- **oq_br_13a50d38**: IMS transaction threshold is set to 0 and MQ max blocks are set to 32.
- **oq_br_fe43edd3**: Uploads are restricted to .txt, .car, and .wsdl files, with only mfdeploy.exe allowed for CGI deployment.
- **oq_br_294e6e18**: The deployment client only accepts application/x-zip-compressed content.
- **oq_br_37c3df9d**: The Deployer service routes to the Web Services and J2EE listener.
- **oq_br_5cfc3951**: The CICS system initialization table is named DEMOSIT.
- **oq_br_cc416267**: WSDL artifacts are expected under a WSDL directory relative to the project location.
- **oq_br_99ff0074**: BMS map artifacts are expected under a BMS directory relative to the project location.
- **oq_br_968a5756**: Services use a hardcoded search order of 1.
- **oq_br_610c6073**: Requested endpoints use wildcard host and port binding.
- **oq_br_a1ff86e4**: The JES service is assigned search order 1, making it the first or highest-priority service in lookup order.
- **oq_br_a7917d2f**: Only services marked Available are active for this JES service definition.
- **oq_br_6ab65f68**: The service configuration is pinned to structure version 16.
- **oq_br_9c36f82e**: Transaction routing mode is hardcoded as Unknown for the service.
- **oq_br_d62cd193**: Logging is explicitly turned off for the service.
- **oq_br_7126aafc**: Services are bound to a hardcoded listener UID.
- **oq_br_03540237**: The JES initiator accepts only alphanumeric job classes A-Z and 0-9.
- **oq_br_dedec2d1**: The initiator common name INITALL implies a catch-all initiator for all configured job classes.
- **oq_br_a20c98a2**: The package list is empty, so no deployment packages are configured.
- **oq_br_d7ebc336**: The JES printer list is empty, so no JES printers are configured.
- **oq_br_acd8afa9**: Bank signon ID is limited to a maximum length of 5 characters.
- **oq_br_d659150e**: Bank user ID is limited to a maximum length of 5 characters.
- **oq_br_e8a27c43**: Bank password is limited to a maximum length of 8 characters.
- **oq_br_1850d916**: Input fields use a BRE_I_BANK_* naming convention to identify bank-related signon credentials.
- **oq_br_c6c430fc**: The input flag is constrained to a single-character string.
- **oq_br_e122c38b**: The error message field is limited to 75 characters.
- **oq_br_372d767e**: The bank signon identifier is limited to 5 characters.
- **oq_br_c9e6c52c**: The bank user ID is limited to 5 characters.
- **oq_br_a10b4b91**: The bank user name or alternate user identifier field is limited to 25 characters.
- **oq_br_3f7d4695**: Fields prefixed with BRE_O appear to represent output values from the signon response.
- **oq_br_ef6b27a3**: The response payload is grouped under an output structure name.
- **oq_br_1db808fa**: The caller communication area is capped at 4096 one-byte entries.
- **oq_br_fade6688**: Bank customer record IDs are fixed at 5 characters.
- **oq_br_f1eddd7f**: Only a CICS READ response of NORMAL is treated as a successful customer lookup.
- **oq_br_62d60973**: All non-NORMAL CICS READ responses are collapsed into a single 'person not found' outcome.
- **oq_br_d575f066**: The input person PID is used directly as the bank customer record ID.
- **oq_br_b53e0544**: Customer details are always read from the hardcoded BNKCUST file.
- **oq_br_050f8c00**: The standard CENTRY copybook entry logic is commented out.
- **oq_br_4be60ab7**: The standard CRETURN copybook return logic is commented out.
- **oq_br_9e1cff29**: The returned communication area is copied starting at position 1 for the calculated COMMAREA length.
- **oq_br_fd96a240**: The CRETURN copybook invocation is commented out.
- **oq_br_4ff4c8b5**: Input flag is limited to a single-character code.
- **oq_br_95485081**: Error messages are capped at 75 characters.
- **oq_br_68a24b70**: Bank sign-on IDs are restricted to 5 characters.
- **oq_br_4422ac33**: Bank user IDs are restricted to 5 characters.
- **oq_br_8f55102c**: The bank user name or user-id narrative field is limited to 25 characters.
- **oq_br_f38e7d10**: User-related validation is delegated to a routine named UserVal.
- **oq_br_f8fcb035**: Message data is fixed at 80 characters.
- **oq_br_0214e7af**: Security is considered required only when the flag value is literal 'Y'.
- **oq_br_25b7213f**: Security processing is delegated to a hardcoded program named SSECUREP.
- **oq_br_a366ecc2**: Any password request not explicitly recognized is treated as a no-operation.
- **oq_br_26f514ff**: The tilde character is used as a placeholder and converted to spaces in output messages.
- **oq_br_e4f9f919**: The CENTRY copybook include is commented out.
- **oq_br_47291c55**: Password operations are routed by PSWD-prefixed condition names such as PSWD-SIGNON.
- **oq_br_46c01b9d**: A tilde character in outbound messages is treated as a display placeholder and converted to a space before returning the message.
- **oq_br_a42744e7**: The standard CRETURN copybook invocation is commented out while equivalent return logic appears inline immediately after it.
- **oq_br_6a6dd24b**: If SIGNON fails with USERIDERR and subresponse code 8, the program lowercases the user ID and retries authentication.
- **oq_br_68e0f550**: Only non-NORMAL CICS signon responses enter the error-message handling path.
- **oq_br_c309f533**: NOTAUTH responses receive special authentication-error handling distinct from other CICS failures.
- **oq_br_69394c76**: NOTAUTH subresponse code 1 is treated as the condition where a password is required.
- **oq_br_32b269f0**: NOTAUTH subresponse code 2 is treated as the condition where the supplied password is wrong.
- **oq_br_93f2943c**: NOTAUTH subresponse code 3 is treated as the condition where a new password is required.
- **oq_br_3e834140**: NOTAUTH subresponse code 4 is treated as the condition where the new password is unacceptable.
- **oq_br_229189af**: NOTAUTH subresponse code 19 is treated as the condition where the user ID is revoked.
- **oq_br_8a48c4a0**: USERIDERR responses receive special user-ID error handling distinct from other CICS failures.
- **oq_br_60428b30**: USERIDERR subresponse code 8 is treated as an unknown user ID condition if the lowercase retry does not resolve it.
- **oq_br_593a4783**: USERIDERR subresponse code 30 is treated as a blank or null user ID condition.
- **oq_br_71088c48**: INVREQ responses are handled as a distinct signon failure category with fallback diagnostic message construction.
- **oq_br_7ae99876**: A default message is generated only when the message buffer is blank; existing message text is not overwritten.
- **oq_br_bc025c34**: The authentication failure message hardcodes NOTAUTH as the displayed EIBRESP value.
- **oq_br_79e27d8b**: During signon error handling, INVREQ is excluded from the generic invalid-request branch.
- **oq_br_43ac6e71**: During signon error handling, NOTAUTH is excluded from the generic invalid-request branch.
- **oq_br_8ed9e012**: During signon error handling, USERIDERR is excluded from the generic invalid-request branch.
- **oq_br_a6d8455c**: A NORMAL response from CICS SIGNOFF immediately exits the signoff process without displaying any message.
- **oq_br_bf48b639**: During signoff, INVREQ is handled as an invalid operation instead of falling into the generic invalid-request path.
- **oq_br_618ae284**: A tilde character is used as a hardcoded terminator for calculating log message length.
- **oq_br_69496393**: Security processing is triggered only when the security flag has the literal value 'Y'.
- **oq_br_758d5092**: A blank security flag means security is not required.
- **oq_br_417eb8e8**: Logic to force security to be required exists but is commented out.
- **oq_br_1c98e419**: The program explicitly sets security as not required before returning the flag to the caller.
- **oq_br_dbe8f797**: The name SECURITY-REQUIRED ties the flag value directly to the business decision of whether authentication processing is needed.
- **oq_br_092afa2a**: A sign-on ID of GUEST is treated as a special case and exits validation without password or customer verification.
- **oq_br_bac58d3c**: Sign-on IDs are normalized to uppercase before validation.
- **oq_br_d3b24630**: LOW-VALUES is used as the sentinel meaning the user ID was not provided.
- **oq_br_c95f422d**: LOW-VALUES is used as the sentinel meaning the password was not provided.
- **oq_br_17b7d3ed**: For password validation, user IDs beginning with Z are remapped to begin with B.
- **oq_br_1096f1df**: For customer lookup, person IDs beginning with Z are remapped to begin with B.
- **oq_br_75c3eb58**: A code comment explicitly states the Z-to-B remapping rule for users.
- **oq_br_a5433920**: A nonblank password service message is treated as an error condition.
- **oq_br_a3ddae6f**: User IDs beginning with prefix "Z" are treated as if they begin with "B" for customer lookup.
- **oq_br_27ca8dab**: After validation, BANK-USERID values with a leading "Z" are rewritten to leading "B" before being stored/output.
- **oq_br_48deab05**: Only the first character of the person ID is inspected to determine special handling.
- **oq_br_5be03dce**: A lookup result with a blank person PID is treated as an invalid user/customer and routed to validation error handling.
- **oq_br_a32eee99**: Abend codes are constrained to a fixed 4-character value.
- **oq_br_208b40fa**: The abend culprit identifier is constrained to 8 characters.
- **oq_br_96c7983b**: The abend reason text is limited to 50 characters.
- **oq_br_d87b3528**: The abend message text is limited to 72 characters.
- **oq_br_aaa067f3**: Person/customer identifiers are constrained to exactly 5 characters.
- **oq_br_49f5ad32**: Returned person names are constrained to 25 characters.
- **oq_br_3eaa4d50**: Fields prefixed with CD01I represent input/request data.
- **oq_br_65974737**: Fields prefixed with CD01O represent output/response data.
- **oq_br_a3981409**: The shared BANK-EVERYTHING communication area is fixed at 6144 bytes.
- **oq_br_3f02280a**: An alternate FILLER redefine of BANK-EVERYTHING is commented out.
- **oq_br_538ddd77**: CICS is a hardcoded accepted execution environment code.
- **oq_br_7d28f38b**: IMS is a hardcoded accepted execution environment code.
- **oq_br_0f5b5ac5**: INET is a hardcoded accepted execution environment code.
- **oq_br_bda8c175**: Colour display is enabled using the single-character code '1'.
- **oq_br_e79c4a72**: Colour display is disabled using the single-character code '0'.
- **oq_br_f45e9447**: An active conversation is represented by the code '1'.
- **oq_br_76086e30**: ENTER is a recognized hardcoded user action identifier.
- **oq_br_1b9aa7ca**: PFK01 is a recognized hardcoded function-key action identifier.
- **oq_br_625552aa**: Map access supports a hardcoded GET function.
- **oq_br_af0fd626**: Map access supports a hardcoded PUT function.
- **oq_br_b92b5bd8**: Help mode is activated by the literal value HELP.
- **oq_br_1b9b6077**: Help screen numbers are limited to two numeric digits.
- **oq_br_e7afff2e**: Paging status code '1' means the first page.
- **oq_br_8ab49dc0**: Paging status code '2' means a middle page.
- **oq_br_67f46a24**: Paging status code '3' means the last page.
- **oq_br_6ea7c3cc**: The return flag is turned on using the code '1'.
- **oq_br_398e00d3**: Return messages are capped at 75 characters.
- **oq_br_47d4ec17**: A return message is considered off when it contains LOW-VALUES.
- **oq_br_e2826eac**: A bank return flag is considered ON only when it contains the hardcoded value '1'.
- **oq_br_e70352cd**: A signon ID whose first character is 'Z' is classified as a PROBLEM-USER.
- **oq_br_e08715eb**: The literal user ID 'GUEST' is treated as a named special user category.
- **oq_br_1e76cca2**: Help content is marked as found using the hardcoded status value 'Y'.
- **oq_br_27b0a831**: Help content is marked as not found using the hardcoded status value 'N'.
- **oq_br_8e69da58**: Each help text line is limited to 75 characters.
- **oq_br_a71f8612**: Screen 20 supports exactly 7 selectable fields.
- **oq_br_c3105222**: The screen 30 service message is limited to 62 characters.
- **oq_br_f1989814**: Screen 30 input data is limited to six repeated account/detail rows.
- **oq_br_fabdcf4b**: A transaction is considered present when the transaction marker field contains an asterisk.
- **oq_br_4c16410b**: ATM functionality is controlled by a one-character enabled flag.
- **oq_br_a9aa594e**: The ATM limit field allows only three characters.
- **oq_br_01c85e1f**: Only three recurring payment field groups are modeled for Screen 35.
- **oq_br_1a429a2c**: Recurring payment day is stored as a two-character field.
- **oq_br_6bec03f0**: Screen 40 transaction history is limited to eight repeated transaction rows.
- **oq_br_7dab2840**: A blank value in the address-change action field means an address change request has been initiated.
- **oq_br_4ee3f102**: The address-change action code 'V' means the change is in verification mode.
- **oq_br_d0b6c0e9**: The address-change action code 'U' means the verified address change should be committed.
- **oq_br_3528522a**: A blank value in the print action field means a print request has been made.
- **oq_br_464b4af2**: The print action code 'C' means the print action has been confirmed.
- **oq_br_61fe413b**: The transfer screen is designed around a fixed set of numbered account rows, reaching at least account row 6.
- **oq_br_88c94644**: Screen 90 can contain only 19 repeated text lines.
- **oq_br_5479c994**: Each Screen 90 line is capped at 75 characters.
- **oq_br_66347cfe**: Account identifiers on the transfer screen are fixed at 9 characters.
- **oq_br_f2fd592d**: Contact identifiers are fixed at 5 characters.
- **oq_br_53cbf39e**: State values are stored as 2-character codes.
- **oq_br_2c447b70**: The screen data structure supports exactly 8 selectable fields/options.
- **oq_br_c09f957b**: Each screen selection text value is limited to 40 characters.
- **oq_br_2313eb61**: Each selection identifier is limited to a single character.
- **oq_br_6dfc2260**: Selection fields are explicitly named SEL1 through SEL8, implying a fixed ordered set of screen choices.
- **oq_br_eeceb91b**: Customer records are fixed at 250 characters.
- **oq_br_0eaab6b0**: Customer/person identifier is fixed at 5 characters.
- **oq_br_cfa0231e**: Social insurance number is fixed at 9 characters.
- **oq_br_4b638de3**: State or province code is fixed at 2 characters.
- **oq_br_fcb28ff9**: Postal code is fixed at 6 characters.
- **oq_br_ec9555f7**: Customer records include a one-character flag controlling whether physical mail should be sent.
- **oq_br_60ee239b**: Customer records include a one-character flag controlling whether email should be sent.
- **oq_br_64596e36**: ATM PIN is fixed at 4 characters.
- **oq_br_f1f63261**: The direct COBOL call to DBANK01P is disabled in favor of the active CICS LINK invocation.
- **oq_br_0fffa199**: The copybook distinguishes environment-specific variants for CICS, IMS, and INET.
- **oq_br_861c6385**: Operation code '0' means no password action should be performed.
- **oq_br_d72adf75**: Operation code '1' means sign-on.
- **oq_br_5e3df900**: Operation code '2' means sign-off.
- **oq_br_4a7fa623**: User IDs are limited to 8 characters.
- **oq_br_08d23371**: Passwords are limited to 8 characters.
- **oq_br_9df0069f**: Returned security messages are limited to 75 characters.
- **oq_br_daf61129**: Fields prefixed with CPSWDD01I are treated as input fields for the password operation interface.
- **oq_br_6faaf8ff**: The called data module is hardcoded as program SPSWD01P rather than being externally configured.
- **oq_br_0f6667ab**: A direct COBOL CALL to SPSWD01P is present but commented out, leaving CICS LINK as the active invocation method.
- **oq_br_119b5018**: The copybook is explicitly identified as the CICS version, implying environment-specific copybook variants.
- **oq_br_f22e7fb6**: The comment states that CICS commands are used by default to call the module.
- **oq_br_9f1ba36d**: Bank sign-on IDs are constrained to exactly 5 characters.
- **oq_br_c4ccd45c**: Bank user IDs are constrained to exactly 5 characters.
- **oq_br_71ca3e84**: Bank passwords are constrained to exactly 8 characters.
- **oq_br_b98828ff**: Input authentication-related fields are grouped under a bank input structure using the BRE-I-BANK prefix.
- **oq_br_6dbe1d1f**: The structure is explicitly named as a BRE output structure, implying these fields are intended for outbound BRE data only.
- **oq_br_0063ec29**: The input flag is constrained to a single character.
- **oq_br_af5d9d37**: The error message field is hardcoded to 75 characters.
- **oq_br_f72b422e**: The bank signon identifier is hardcoded to 5 characters.
- **oq_br_57196d69**: The bank user ID is hardcoded to 5 characters.
- **oq_br_cf3719a7**: The bank user ID name/description field is hardcoded to 25 characters.
- **oq_br_e0bb783d**: The JVM server binding is explicitly disabled by the hardcoded sentinel value "notUsed".
- **oq_br_b96d281f**: The repository setting is explicitly disabled by the hardcoded sentinel value "notUsed".
- **oq_br_de944c58**: The application handler class is explicitly disabled by the hardcoded sentinel value "notUsed".
- **oq_br_3690e3fc**: The handler name indicates this pipeline is intended to use a CICS JSON Java handler.
- **oq_br_587e6d75**: The CICS communication area is bounded to between 1 and 4096 single-character entries.
- **oq_br_bf341fb4**: Customer address details are copied to the output only when the CICS read response is NORMAL.
- **oq_br_10c15ec7**: Any non-NORMAL CICS read response is handled as a failed lookup or bad read.
- **oq_br_4054709f**: A failed read marks the output contact ID with HIGH-VALUES as a sentinel value.
- **oq_br_62ed043a**: On read failure, the literal message 'Bad VSAM read' is placed in the contact name field.
- **oq_br_cbfa60ba**: The input contact ID is used directly as the bank customer record key.
- **oq_br_1953109a**: Address/contact data is read from the hardcoded BNKCUST file.
- **oq_br_5ffd7fe9**: The bank customer PID field is returned as the contact ID.
- **oq_br_fd574fab**: Postal mail preference is copied with the contact address output.
- **oq_br_7efc10aa**: The primary CONTACT field is fixed at 5 characters.
- **oq_br_07b5c058**: CONTACT0 is fixed at 25 characters.
- **oq_br_edae0ebb**: CONTACT1 is fixed at 25 characters.
- **oq_br_7923fdeb**: CONTACT2 is fixed at 25 characters.
- **oq_br_d3c8eb97**: CONTACT3 is fixed at 2 characters.
- **oq_br_0f5f8295**: CONTACT4 is fixed at 6 characters.
- **oq_br_bf823d52**: CONTACT5 is fixed at 6 characters.
- **oq_br_fc0cfc51**: CONTACT6 is fixed at 12 characters.
- **oq_br_2e5c0cde**: CONTACT7 is fixed at 30 characters.
- **oq_br_c233a688**: CONTACT8 is fixed at 1 character.
- **oq_br_c2810a09**: CONTACT9 is fixed at 1 character.
- **oq_br_64c9c9ce**: The driver delegates processing to a module named READADDR, indicating the transaction is specifically for reading address/contact data.
- **oq_br_b48d66f4**: The communication area is capped at 4096 one-byte occurrences.
- **oq_br_6a15b31f**: Bank customer record IDs are treated as fixed-length 5-character values.
- **oq_br_410d2335**: The transaction reads and rewrites the hardcoded BNKCUST file, implying this is the bank customer master record store.
- **oq_br_c4697d73**: Any read response other than DFHRESP(NORMAL) prevents the update from proceeding.
- **oq_br_5abdab58**: HIGH-VALUES is used as a sentinel output contact ID.
- **oq_br_f1d60dcd**: The literal message 'Unable to lock record' is written into the contact-name output field on read/lock failure.
- **oq_br_1b542f16**: Input contact address fields directly overwrite customer record address fields.
- **oq_br_5761567c**: The send-mail preference from the input is persisted directly to the customer record.
- **oq_br_545c63d1**: The send-email preference from the input is persisted directly to the customer record.
- **oq_br_a46918a9**: A successful output message is produced only when the rewrite response is DFHRESP(NORMAL).
- **oq_br_f5fac5f1**: The literal message 'Update OK' is written into the contact-name output field after a successful rewrite.
- **oq_br_64ed1354**: A CICS response of DFHRESP(NORMAL) is treated as the only successful update outcome.
- **oq_br_112a3134**: Any CICS response other than DFHRESP(NORMAL) is treated as an update failure.
- **oq_br_6363f365**: HIGH-VALUES is used as a sentinel value for the output contact ID after a successful update.
- **oq_br_0b5717ab**: On update failure, the output data area is cleared to spaces.
- **oq_br_1055afef**: The literal message 'Update OK' is hardcoded as the success response text.
- **oq_br_77a3d2d6**: The literal message 'Update failed' is hardcoded as the failure response text.
- **oq_br_cc6738b9**: The primary outbound contact field is constrained to exactly 5 characters.
- **oq_br_c09b4743**: Outbound contact detail field CONTACT8 is constrained to exactly 25 characters.
- **oq_br_2303c529**: Outbound contact detail field CONTACT11 is constrained to exactly 2 characters.
- **oq_br_a0e1cc9b**: Outbound contact detail field CONTACT12 is constrained to exactly 6 characters.
- **oq_br_870b1880**: Outbound contact detail field CONTACT14 is constrained to exactly 12 characters.
- **oq_br_c67f08de**: Outbound contact detail field CONTACT15 is constrained to exactly 30 characters.
- **oq_br_d571a40f**: Outbound contact fields CONTACT16 and similar one-character fields are represented as single-character values.
- **oq_br_2f4ee376**: The CICS response code is stored as an 8-digit signed binary value.
- **oq_br_f1f8c858**: The driver delegates processing to a hardcoded module named UPDTADDR.
- **oq_br_d3693b78**: Input function is hardcoded to support a one-character read operation code of 'R'.
- **oq_br_9254e527**: Input function is hardcoded to support a one-character write operation code of 'W'.
- **oq_br_5ff9bff8**: Contact identifiers are constrained to exactly 5 characters.
- **oq_br_1d8d9192**: Contact names are constrained to 25 characters.
- **oq_br_432ad761**: Contact state is constrained to 2 characters.
- **oq_br_b47fa7a8**: Contact country is constrained to 6 characters.
- **oq_br_1cc99698**: Contact postal code is constrained to 6 characters.
- **oq_br_3d57cbbb**: Contact telephone number is constrained to 12 characters.
- **oq_br_48d99722**: Contact email address is constrained to 30 characters.
- **oq_br_5937fbfd**: Separate one-character contact preference flags exist for sending physical mail and email.
- **oq_br_913f6d1c**: Customer records are fixed-width at 250 characters.
- **oq_br_c7454d68**: Customer IDs are constrained to 5 characters.
- **oq_br_2f44654e**: Customer SIN values are stored as exactly 9 characters.
- **oq_br_a402d6f3**: State or province is stored as a 2-character code.
- **oq_br_4ed8331c**: Postal code is limited to 6 characters.
- **oq_br_c08aea8f**: Telephone numbers are limited to 12 characters.
- **oq_br_c1c2897a**: Email addresses are limited to 30 characters.
- **oq_br_4626215a**: Postal mail preference is represented as a single-character flag.
- **oq_br_536be4e2**: Email communication preference is represented as a single-character flag.
- **oq_br_400cd2c5**: ATM PINs are stored as exactly 4 characters.
- **oq_br_dd3c6693**: Contact values are stored as a fixed 5-character field.
- **oq_br_30b0bb44**: The structure name marks this record as a BRE input structure.
- **oq_br_b751b52e**: The field name identifies the value as a contact-related input field.
- **oq_br_e96522bc**: Fields prefixed with BRE-O are treated as output-side BRE fields, grouped under an output structure.
- **oq_br_676444e9**: The CD02O group name identifies this as the output version of the CD02 contact data layout.
- **oq_br_e2544a92**: The base contact field is fixed at 5 characters.
- **oq_br_f385d576**: Contact subfields CONTACT0 through CONTACT2 are fixed at 25 characters each.
- **oq_br_2873564d**: CONTACT3 is constrained to exactly 2 characters.
- **oq_br_625de251**: CONTACT4 and CONTACT5 are fixed at 6 characters each.
- **oq_br_5b682771**: CONTACT6 is fixed at 12 characters.
- **oq_br_726aea51**: CONTACT7 is fixed at 30 characters, making it the widest contact subfield in the structure.
- **oq_br_4a803510**: CONTACT8 and CONTACT9 are single-character fields.
- **oq_br_5a5c054a**: The response field is a signed 8-digit binary number.
- **oq_br_4a46e40b**: The structure is explicitly named as an input structure for BRE processing.
- **oq_br_ccba8daf**: The base contact field is hardcoded to exactly 5 characters.
- **oq_br_cfa88924**: CONTACT0 is hardcoded to exactly 25 characters.
- **oq_br_22035a26**: CONTACT1 is hardcoded to exactly 25 characters.
- **oq_br_792e5998**: CONTACT2 is hardcoded to exactly 2 characters.
- **oq_br_19da96ff**: CONTACT3 is hardcoded to exactly 6 characters.
- **oq_br_18fb8b1d**: CONTACT4 is hardcoded to exactly 6 characters.
- **oq_br_fd3c5056**: CONTACT5 is hardcoded to exactly 30 characters.
- **oq_br_3b13c6c0**: CONTACT6 is hardcoded to exactly 1 character.
- **oq_br_2692e968**: CONTACT7 is hardcoded to exactly 1 character.
- **oq_br_1bb2f7be**: Contact attributes are named with numeric suffixes rather than descriptive business names.
- **oq_br_358520cd**: Contact identifier/output field is fixed at 5 characters.
- **oq_br_bc34a57f**: Several contact-related text fields are fixed at 25 characters.
- **oq_br_ce3fdeb8**: A contact subfield is constrained to 2 characters.
- **oq_br_7cc755a0**: Contact subfields are constrained to 6 characters.
- **oq_br_b7d4a544**: A contact subfield is constrained to 12 characters.
- **oq_br_65aec343**: A contact subfield is constrained to 30 characters.
- **oq_br_a61cf705**: Two contact subfields are single-character flags.
- **oq_br_d1e079a2**: Fields prefixed with BRE-O appear to denote Business Rules Engine output values.
- **oq_br_4d400446**: Contact fields are numbered CONTACT8 through CONTACT17, implying positional business meaning rather than descriptive names.
- **oq_br_48ac98e8**: The EIB response field is stored as an 8-digit signed binary number.
- **oq_br_f8ec1d1a**: The go-back flag is a single numeric digit.
- **oq_br_8fcdbea7**: The contact input field is limited to a maximum length of 5 characters.
- **oq_br_29651822**: The field name indicates this is an input contact field, likely a contact code rather than free-form contact data.
- **oq_br_c691fa44**: The response is organized as a BRE output structure, implying this schema is exposing a legacy business-rules-engine or batch-style output record.
- **oq_br_34c5fbb4**: The CONTACT fields use numeric suffixes, implying a fixed positional contact layout rather than a normalized list of named attributes.
- **oq_br_f8cfc49d**: One output contact string is capped at 5 characters.
- **oq_br_44260f94**: A contact string field is capped at 25 characters.
- **oq_br_cca4acbe**: Another contact string field is capped at 25 characters.
- **oq_br_57c15d84**: A third contact string field is capped at 25 characters.
- **oq_br_8f074b90**: A contact string field is capped at 2 characters.
- **oq_br_65a7eb63**: A contact string field is capped at 6 characters.
- **oq_br_319d456d**: Another contact string field is capped at 6 characters.
- **oq_br_10cb4928**: A contact string field is capped at 12 characters.
- **oq_br_f4eed388**: A contact string field is capped at 30 characters.
- **oq_br_cd35e5ed**: A contact string field is capped at 1 character.
- **oq_br_18dc94ee**: Another contact string field is capped at 1 character.
- **oq_br_7617e93f**: The response includes an EIBRESP field, implying the API exposes a legacy CICS-style response/status code.
- **oq_br_4d0a7783**: The input payload is organized under a BRE-specific input structure, implying fields are grouped as business-rule-engine input data.
- **oq_br_05213d51**: The base contact field is limited to 5 characters.
- **oq_br_5d0c5255**: Contact fields CONTACT0 and CONTACT1 are limited to 25 characters.
- **oq_br_40525de7**: CONTACT2 is limited to 2 characters.
- **oq_br_cee6ccf6**: CONTACT3 and CONTACT4 are limited to 6 characters.
- **oq_br_295b3013**: CONTACT5 is limited to 30 characters.
- **oq_br_692f400f**: CONTACT6 and CONTACT7 are limited to a single character.
- **oq_br_63b59220**: Contact-related input fields are encoded as BRE_I_CD02I_CONTACT with numeric suffixes instead of descriptive names.
- **oq_br_d7396577**: BRE_O_CD02O_CONTACT is capped at 5 characters.
- **oq_br_b561ab9d**: BRE_O_CD02O_CONTACT8 is capped at 25 characters.
- **oq_br_834f305c**: BRE_O_CD02O_CONTACT9 is capped at 25 characters.
- **oq_br_4b937f32**: BRE_O_CD02O_CONTACT10 is capped at 25 characters.
- **oq_br_fdae0976**: BRE_O_CD02O_CONTACT11 is capped at 2 characters.
- **oq_br_b5887f5c**: BRE_O_CD02O_CONTACT12 is capped at 6 characters.
- **oq_br_38651b9c**: BRE_O_CD02O_CONTACT13 is capped at 6 characters.
- **oq_br_93c6341b**: BRE_O_CD02O_CONTACT14 is capped at 12 characters.
- **oq_br_c60e335b**: BRE_O_CD02O_CONTACT15 is capped at 30 characters.
- **oq_br_e8bd6108**: BRE_O_CD02O_CONTACT16 is capped at 1 character.
- **oq_br_c18a0743**: BRE_O_CD02O_CONTACT17 is capped at 1 character.
- **oq_br_805b730a**: The BRE_OUT_OUTPUT_STRUCTURE naming implies this schema models an output-only business response structure.
- **oq_br_d44e0233**: The numbered CONTACT8 through CONTACT17 fields imply positional contact attributes instead of self-describing names.
- **oq_br_227be42e**: RW_GOBACK_FLAG is an integer control flag exposed in the response structure.
- **oq_br_8258b9ad**: The JVM server is explicitly marked with the sentinel value "notUsed" rather than a real server name.
- **oq_br_f337c4fd**: The repository setting is explicitly marked with the sentinel value "notUsed" rather than a real repository name.
- **oq_br_02368e70**: The application handler class is explicitly marked with the sentinel value "notUsed" rather than a concrete class name.
- **oq_br_51e320af**: Gradle daemon JVM heap is capped at 2048 MB and file encoding is forced to UTF-8.
- **oq_br_31e806f0**: Parallel Gradle execution is intentionally disabled by being left commented out.
- **oq_br_0cb5169c**: The build is configured around the AndroidX package namespace.
- **oq_br_a743994a**: Third-party dependencies are automatically converted to AndroidX compatibility.
- **oq_br_dd6b8e4f**: The Gradle wrapper is constrained to a fixed JVM heap size of 64 MB for both initial and maximum memory.
- **oq_br_e9abce9c**: Only an ERRORLEVEL value of 0 is treated as successful Java detection and allows execution to continue.
- **oq_br_7366770f**: Windows_NT is the only OS name that triggers use of local command scope.
- **oq_br_7d3abad3**: Failures return exit code 1.
- **oq_br_1e940baf**: The Gradle application name is derived from the script base name.
- **oq_br_5e327a95**: The login layout design surface is hardcoded to a zoom level of 0.16.
- **oq_br_ccd88b72**: The project is pinned to Java SDK version 1.8.
- **oq_br_9b4797df**: The layout name indicates a dedicated login activity screen.
- **oq_br_37adbc89**: The package name identifies this code as belonging to an account balance UI module.
- **oq_br_338e494a**: The test hardcodes the expected Android application package name as com.example.accountbalanceui.
- **oq_br_b8d92f6e**: The app is explicitly packaged as an account balance UI application.
- **oq_br_792652c2**: The login screen is configured as the main Android entry activity.
- **oq_br_6fae2c9e**: The launcher activity is under a login UI namespace.
- **oq_br_e586ceca**: A separate BalanceActivity exists outside the login namespace.
- **oq_br_9da2816b**: A previously hardcoded Retrofit base URL points to the lab.gdy.club host on port 8011.
- **oq_br_677e6733**: The API client is constructed from a parameter named base_URL, implying that all service calls share a configurable base endpoint.
- **oq_br_2fe85e39**: All API calls are hardcoded to send requests as JSON using the Content-Type application/json header.
- **oq_br_7cb9192f**: The sign-on endpoint is under the cics path and is named signon, implying authentication is routed through a CICS-backed service.
- **oq_br_bcf9d17e**: The balance endpoint is under the cics path and uses the abbreviated name balnce instead of balance.
- **oq_br_c5af73d5**: Accounts with a blank account number are skipped and not displayed.
- **oq_br_827c551d**: The last character of the balance string is removed before parsing.
- **oq_br_0a81efa7**: Parsed balances are divided by 10 before presentation.
- **oq_br_53ce7a68**: A transaction flag value of "*" means transactions are available; any other value means they are not.
- **oq_br_53378e10**: The balance request uses the misspelled key "balnce" as the operation wrapper.
- **oq_br_faf71d35**: Account data is expected under an OUT03O-prefixed legacy output array.
- **oq_br_fba8f34d**: Balance calls are hardwired to a specific backend host and port 5483.
- **oq_br_5e740a45**: Login authentication logic is marked as unfinished or deferred.
- **oq_br_6cb22695**: The username is sent using the bank-specific sign-on field BRE_I_BANK_SIGNON_ID.
- **oq_br_afce69fd**: Login inputs are wrapped in a named BRE input structure before being sent.
- **oq_br_12fbded9**: The authentication service endpoint and port 9876 are hardcoded.
- **oq_br_3894dcf1**: Only successful HTTP responses are processed for login; unsuccessful responses are treated as login failure.
- **oq_br_c6d39e10**: Input flag value 0 means the user is logged in successfully.
- **oq_br_a4ffcccf**: Input flag value 1 means login failed and an error message should be used.
- **oq_br_ce0bcc18**: Login failure details are expected in BRE_O_WS_ERROR_MSG.
- **oq_br_61b8aad6**: Logout revocation logic is marked as unfinished or deferred.
- **oq_br_d1d2ac82**: User credentials may be cached locally, but the code comments require/recommend encryption if that caching is implemented.
- **oq_br_7fbde8c7**: The repository is implemented as a singleton, allowing only one shared LoginRepository instance.
- **oq_br_35ce1ea3**: Only successful login results are cached as the logged-in user; failed or other result types are excluded from cache updates.
- **oq_br_1a1439f8**: A null user value represents the absence of a logged-in session.
- **oq_br_ecc08269**: Result outcomes are constrained to two named states: Success and Error.
- **oq_br_6152e99a**: An unrecognized Result subtype is rendered as an empty string rather than an explicit error or status.
- **oq_br_ffa4df38**: The model is intended to represent only users who are currently logged in, not arbitrary user records.
- **oq_br_ac5fc7cf**: A logged-in user is represented only by a user ID and display name.
- **oq_br_001d565d**: The package name places this class in the login UI area of an account-balance application.
- **oq_br_79cc4342**: The logged-in user UI model carries only a user id and display name.
- **oq_br_0cc906e6**: The login button is enabled only when the form state is marked valid.
- **oq_br_bc367473**: Navigation to the authenticated user flow occurs only when the login result contains a non-null success value.
- **oq_br_1aac18d6**: Pressing the keyboard action submits login only for the IME_ACTION_DONE action.
- **oq_br_e253fb3e**: The activity result is hardcoded to RESULT_OK after a non-null login result is processed.
- **oq_br_83d55424**: The code indicates the login activity was intended to be finished after successful login, but the finish call is commented out.
- **oq_br_9505e666**: A TODO marks the successful-login experience as an explicit business workflow to initiate.
- **oq_br_2cd7442a**: Successful login routes users to BalanceActivity.
- **oq_br_bab09172**: The user identifier is passed to the next activity using the hardcoded key uid.
- **oq_br_ef9a1d27**: The display name is passed to the next activity using the hardcoded key uname.
- **oq_br_4b4f0fbe**: The successful login welcome toast uses the hardcoded LENGTH_LONG display duration.
- **oq_br_16ef21cc**: When the form state is created with username or password errors, the login form is always marked invalid.
- **oq_br_7ecc6040**: A null username error value represents the absence of a username validation error.
- **oq_br_8a4de6e0**: A null password error value represents the absence of a password validation error.
- **oq_br_4a2c7b29**: Username and password validation errors are represented as Integer values rather than text objects.
- **oq_br_6c8e0e7e**: Login outcomes are modeled as either a successful user view or an error message.
- **oq_br_95bb879a**: Only Result.Success is treated as a successful login; all other result types are handled as failures.
- **oq_br_a7ced7ac**: Username validation considers a username valid as long as it is not null.
- **oq_br_51379a9b**: Password validation considers a password valid as long as it is not null.
- **oq_br_34c80a24**: Username validation is explicitly marked as a placeholder rather than a final business rule.
- **oq_br_9aac55d0**: Password validation is explicitly marked as a placeholder rather than a final business rule.
- **oq_br_c9062f4b**: Only LoginViewModel is allowed to be created by this factory; any other ViewModel class is rejected.
- **oq_br_c76361f7**: The factory constructs LoginViewModel using LoginRepository and LoginDataSource, indicating a dedicated login/authentication data path.
- **oq_br_ce733904**: The drawable is fixed at a 108dp by 108dp size.
- **oq_br_09e59693**: The vector viewport is fixed to a 108-unit coordinate system.
- **oq_br_12ded3ae**: The background fill color is hardcoded to Android green #3DDC84.
- **oq_br_ed434a1b**: Grid strokes use a hardcoded 0.8 width.
- **oq_br_98a78eac**: Grid line color is hardcoded as translucent white #33FFFFFF.
- **oq_br_736e33d1**: Vertical grid lines are placed at hardcoded coordinate intervals such as x=9 across a 108-unit canvas.
- **oq_br_36fadabf**: An inner guide grid is bounded by hardcoded coordinates 19 and 89.
- **oq_br_aeb9f2c1**: The vector asset is hard-coded to render as a 108dp by 108dp square.
- **oq_br_8582e921**: The vector coordinate system is fixed to a 108-unit viewport width.
- **oq_br_868247f0**: A semi-transparent black gradient color is hard-coded for the shadow.
- **oq_br_291ee8fe**: The main icon foreground fill is hard-coded to pure white.
- **oq_br_832c0698**: The stroke width is fixed at 1 unit even though the stroke color is transparent.
- **oq_br_1b58df87**: The layout is explicitly identified as a balance-related screen or section.
- **oq_br_e341547e**: The screen is tied to a BalanceActivity controller.
- **oq_br_8e8eeac7**: The heading text uses a get_info resource name.
- **oq_br_02327098**: The heading text size is hardcoded to 20sp.
- **oq_br_78a7b86a**: A TextView is named uid, implying the screen displays a user identifier.
- **oq_br_3b2adc00**: User detail text size is hardcoded to 15sp.
- **oq_br_632dca5a**: A TextView is named uname, implying the screen displays a user name.
- **oq_br_75832ee7**: The login identifier is expected to be an email address rather than an arbitrary username.
- **oq_br_d6e60d28**: The username field uses an email-address input type.
- **oq_br_fa2fb256**: The password field is treated as a masked password credential.
- **oq_br_c9932ba4**: The login button is hardcoded to be disabled on initial screen render.
- **oq_br_36bc5f0f**: The loading indicator is hardcoded to be hidden initially.
- **oq_br_73870fb1**: The username field is positioned with a fixed 96dp top offset.
- **oq_br_71fe7274**: The login button uses a fixed 0.2 vertical bias in the layout.
- **oq_br_6f1753cd**: The loading indicator uses a fixed 0.3 vertical bias in the layout.
- **oq_br_ddbe4be7**: The login identifier is treated as an email address rather than a generic username.
- **oq_br_d7132ea7**: The credential field is explicitly treated as a password input.
- **oq_br_3e73915a**: The username/email field is positioned with a hardcoded 96dp top margin.
- **oq_br_b0d6e6b0**: The password field is placed 8dp below the username/email field.
- **oq_br_a5991a85**: The login button uses a hardcoded 16dp top margin.
- **oq_br_32235027**: The login button uses a hardcoded vertical bias of 0.2.
- **oq_br_bdee83bd**: The login button is disabled by default.
- **oq_br_bd7c35aa**: The loading indicator is hidden by default.
- **oq_br_e8e448cc**: The login content area is hardcoded to a fixed width of 840dp rather than filling the full screen.
- **oq_br_bf3d1d15**: The username/email field is positioned with a hardcoded 96dp top margin.
- **oq_br_2152edd5**: The field named username is configured to accept an email address input type.
- **oq_br_2c991079**: The password field is separated from the username/email field by a hardcoded 8dp top margin.
- **oq_br_cfee4e49**: The password field is explicitly treated as a password input, masking entered text.
- **oq_br_7bf8595b**: The login button is disabled by default, preventing sign-in until other logic enables it.
- **oq_br_918e373d**: The login button placement uses a hardcoded vertical bias of 0.2.
- **oq_br_088a3851**: The loading indicator is hidden by default.
- **oq_br_ff087e73**: The primary purple theme color is hardcoded as the ARGB value #FF6200EE.
- **oq_br_4a2cdf43**: Color names use numeric shade suffixes such as _200, implying a shade hierarchy.
- **oq_br_646429d2**: The teal accent color is hardcoded as the ARGB value #FF03DAC5.
- **oq_br_f0713cfe**: Opaque black is hardcoded as the ARGB value #FF000000.
- **oq_br_143438ec**: Activity horizontal screen margin is hardcoded to 16dp.
- **oq_br_56603e79**: Activity vertical screen margin is hardcoded to 16dp.
- **oq_br_ca0b3140**: Resource names distinguish horizontal and vertical activity margins.
- **oq_br_5fc8702f**: The application is explicitly framed as an account-balance UI.
- **oq_br_a59b493a**: The login identifier resource is named as an email prompt but displays “User ID” to users.
- **oq_br_127ed130**: A missing user ID is treated as invalid input.
- **oq_br_e67452b4**: A missing password is treated as invalid input.
- **oq_br_56fdccb6**: After login, the UI fetches account information.
- **oq_br_352fb9be**: The UI theme is explicitly named for account balance functionality.
- **oq_br_bbfeef47**: The primary brand color is hardcoded to the Material purple_500 shade.
- **oq_br_6a2543df**: The primary variant color is hardcoded to the Material purple_700 shade.
- **oq_br_a950d69b**: Status bar color customization is gated to Android API level 'l'.
- **oq_br_b8b0e73b**: A horizontal margin is hardcoded to 48dp.
- **oq_br_4f2d3bdd**: The dimension name indicates it is intended specifically for horizontal margins on activities.
- **oq_br_572e91db**: The theme is named specifically for an Account Balance UI, implying this resource set is intended for account-balance-facing screens.
- **oq_br_0cb6fd0a**: The primary brand color uses the hardcoded Material shade purple_200.
- **oq_br_516e564d**: The primary variant color uses the hardcoded Material shade purple_700.
- **oq_br_c1c8ec92**: The secondary brand color uses the hardcoded Material shade teal_200.
- **oq_br_000b5c10**: The activity horizontal margin is hardcoded to 200dp.
- **oq_br_4a0d8a29**: The activity horizontal margin is hardcoded to 48dp.
- **oq_br_9c7d9c84**: The unit test hardcodes the expected value 4 and operands 2 and 2 for an addition correctness check.
- **oq_br_c0286c7c**: The test method name `addition_isCorrect` encodes the expectation that the addition operation should produce a correct result.
- **oq_br_71e6e626**: The application is hardcoded to run in development/debug mode.
- **oq_br_7351c869**: The worker/thread allocation assumes 2 threads per processor core.
- **oq_br_0ac7b68a**: CSRF protection is hardcoded as enabled.
- **oq_br_cfe0f999**: The CSRF session signing key is hardcoded in the configuration.
- **oq_br_bcb28d0e**: The application secret key is hardcoded in the configuration.
- **oq_br_2bb682ee**: The payment returned from the loan calculation is constrained to a 9-byte buffer.
- **oq_br_88a922f7**: The error message returned from the loan calculation is constrained to a 75-byte buffer.
- **oq_br_e327f1d3**: The application runs on hardcoded port 8001 and binds to all interfaces.
- **oq_br_f333c550**: The COBOL runtime is initialized with a hardcoded zero argument count.
- **oq_br_05ccc26b**: The form labels define loan amount in dollars, term in months, and interest rate as a percentage.
- **oq_br_37768279**: The external shared library name identifies the core business operation as loan calculation.
- **oq_br_f3580f64**: Loan calculation is only performed for validated POST submissions; GET requests and invalid form submissions are not processed.
- **oq_br_7ac32c76**: The returned monthly payment is constrained to a 9-character buffer.
- **oq_br_a6384e84**: The returned error message is constrained to a 75-character buffer.
- **oq_br_642e06c9**: Loan amount input is expected to be denominated in dollars.
- **oq_br_9cca2b6e**: Loan term input is expected to be expressed in months.
- **oq_br_daa28aac**: Loan interest rate input is expected to be entered as a percentage.
- **oq_br_de02be37**: The application hardcodes the active loan calculation backend to the New_Configuration LoanCalculator DLL.
- **oq_br_234cb7dd**: A returned payment value is treated as a successful monthly payment result.
- **oq_br_7b59d253**: Returned error text is categorized and displayed as an error response.
- **oq_mn_1cb73438**: Low-confidence finding requires review
- **oq_mn_9b8846a2**: Low-confidence finding requires review
- **oq_mn_4e903d72**: Low-confidence finding requires review
- **oq_mn_9f1a661f**: Low-confidence finding requires review
- **oq_mn_c7a8f9f0**: Low-confidence finding requires review
- **oq_mn_9668188a**: Low-confidence finding requires review
- **oq_mn_c4d7743f**: Low-confidence finding requires review
- **oq_mn_aa529b3a**: Low-confidence finding requires review
- **oq_mn_9782bd92**: Low-confidence finding requires review
- **oq_mn_028889ca**: Low-confidence finding requires review
- **oq_mn_dfdbd02e**: Low-confidence finding requires review
- **oq_mn_7319b235**: Low-confidence finding requires review
- **oq_mn_57d2d4e3**: Low-confidence finding requires review
- **oq_mn_3f31477e**: Low-confidence finding requires review
- **oq_mn_84e826aa**: Low-confidence finding requires review
- **oq_mn_15577f19**: Low-confidence finding requires review
- **oq_mn_188c226e**: Low-confidence finding requires review
- **oq_mn_361876c7**: Low-confidence finding requires review
- **oq_mn_20a56998**: Low-confidence finding requires review
- **oq_mn_f6b25c58**: Low-confidence finding requires review
- **oq_mn_5b13b752**: Low-confidence finding requires review
- **oq_mn_4e8d2e05**: Low-confidence finding requires review
- **oq_mn_b8b20576**: Low-confidence finding requires review
- **oq_mn_7d158b5e**: Low-confidence finding requires review
- **oq_mn_92cb8d4a**: Low-confidence finding requires review
- **oq_mn_8c33eb22**: Low-confidence finding requires review
- **oq_mn_b0ef5a60**: Low-confidence finding requires review
- **oq_mn_7150fe47**: Low-confidence finding requires review
- **oq_mn_7e678e6d**: Low-confidence finding requires review
- **oq_mn_cc78c5b7**: Low-confidence finding requires review
- **oq_mn_4de7f027**: Low-confidence finding requires review
- **oq_mn_934971ef**: Low-confidence finding requires review
- **oq_mn_d87ce3b6**: Low-confidence finding requires review
- **oq_mn_333c4fd5**: Low-confidence finding requires review
- **oq_mn_045fcfe3**: Low-confidence finding requires review
- **oq_mn_fa50b55c**: Low-confidence finding requires review
- **oq_mn_92bb2472**: Low-confidence finding requires review
- **oq_mn_8a3da9e1**: Low-confidence finding requires review
- **oq_mn_8fe00cca**: Low-confidence finding requires review
- **oq_mn_814c383d**: Low-confidence finding requires review
- **oq_mn_0e6bee22**: Low-confidence finding requires review
- **oq_mn_a9ce2fd5**: Low-confidence finding requires review
- **oq_mn_3a5459b8**: Low-confidence finding requires review
- **oq_mn_17861b29**: Low-confidence finding requires review
- **oq_mn_620c21d1**: Low-confidence finding requires review
- **oq_mn_68e67a79**: Low-confidence finding requires review
- **oq_mn_23c7c208**: Low-confidence finding requires review
- **oq_mn_718ec04b**: Low-confidence finding requires review
- **oq_mn_7ee52468**: Low-confidence finding requires review
- **oq_mn_4e5f0a1f**: Low-confidence finding requires review
- **oq_mn_4d3643f7**: Low-confidence finding requires review
- **oq_mn_56b9eee6**: Low-confidence finding requires review
- **oq_mn_f19ad783**: Low-confidence finding requires review
- **oq_mn_5f56a772**: Low-confidence finding requires review
- **oq_mn_65d8021a**: Low-confidence finding requires review
- **oq_mn_26257f90**: Low-confidence finding requires review
- **oq_mn_580cce11**: Low-confidence finding requires review
- **oq_mn_03adc648**: Low-confidence finding requires review
- **oq_mn_bfc28ae6**: Low-confidence finding requires review
- **oq_mn_b5d24a72**: Low-confidence finding requires review
- **oq_mn_028d97d1**: Low-confidence finding requires review
- **oq_mn_e46da18c**: Low-confidence finding requires review
- **oq_mn_2f6fd0f0**: Low-confidence finding requires review
- **oq_mn_a6eab65d**: Low-confidence finding requires review
- **oq_mn_bbf3815b**: Low-confidence finding requires review
- **oq_mn_ec97a200**: Low-confidence finding requires review
- **oq_mn_77661cbf**: Low-confidence finding requires review
- **oq_mn_fb875689**: Low-confidence finding requires review
- **oq_mn_050b345a**: Low-confidence finding requires review
- **oq_mn_0944ddec**: Low-confidence finding requires review
- **oq_mn_d7544189**: Low-confidence finding requires review
- **oq_mn_a9abaa69**: Low-confidence finding requires review
- **oq_mn_6808d778**: Low-confidence finding requires review
- **oq_mn_2e83b588**: Low-confidence finding requires review
- **oq_mn_da877754**: Low-confidence finding requires review
- **oq_mn_eb3cdad1**: Low-confidence finding requires review
- **oq_mn_50a8af9d**: Low-confidence finding requires review
- **oq_mn_9d71f5fc**: Low-confidence finding requires review
- **oq_mn_b00481ca**: Low-confidence finding requires review
- **oq_mn_e77f31b4**: Low-confidence finding requires review
- **oq_mn_fadced71**: Low-confidence finding requires review
- **oq_mn_a51bc945**: Low-confidence finding requires review
- **oq_mn_7dca4940**: Low-confidence finding requires review
- **oq_mn_3596c462**: Low-confidence finding requires review
- **oq_mn_1f59add3**: Low-confidence finding requires review
- **oq_mn_906d42b4**: Low-confidence finding requires review
- **oq_mn_23aea155**: Low-confidence finding requires review
- **oq_mn_ab28158b**: Low-confidence finding requires review
- **oq_mn_086b21dd**: Low-confidence finding requires review
- **oq_mn_3570d9e8**: Low-confidence finding requires review
- **oq_mn_84a5ea1a**: Low-confidence finding requires review
- **oq_mn_46572197**: Low-confidence finding requires review
- **oq_mn_ddbc3afc**: Low-confidence finding requires review
- **oq_mn_1f057352**: Low-confidence finding requires review
- **oq_mn_b2ed60b2**: Low-confidence finding requires review
- **oq_mn_289365a8**: Low-confidence finding requires review
- **oq_mn_290910a4**: Low-confidence finding requires review
- **oq_mn_433ae218**: Low-confidence finding requires review
- **oq_mn_bc354edd**: Low-confidence finding requires review
- **oq_mn_f60abf52**: Low-confidence finding requires review
- **oq_mn_4f32484c**: Low-confidence finding requires review
- **oq_mn_767d20ee**: Low-confidence finding requires review
- **oq_mn_96691177**: Low-confidence finding requires review
- **oq_mn_7a522f1b**: Low-confidence finding requires review
- **oq_mn_6a719738**: Low-confidence finding requires review
- **oq_mn_c64c43e8**: Low-confidence finding requires review
- **oq_mn_50fd2a68**: Low-confidence finding requires review
- **oq_mn_5273305e**: Low-confidence finding requires review
- **oq_mn_778dfb3c**: Low-confidence finding requires review
- **oq_mn_f8aff1f1**: Low-confidence finding requires review
- **oq_mn_7b6ea96c**: Low-confidence finding requires review
- **oq_mn_08f99456**: Low-confidence finding requires review
- **oq_mn_b225d51f**: Low-confidence finding requires review
- **oq_mn_0a509c35**: Low-confidence finding requires review
- **oq_mn_a8247393**: Low-confidence finding requires review
- **oq_mn_25614a49**: Low-confidence finding requires review
- **oq_mn_9b3f9764**: Low-confidence finding requires review
- **oq_mn_2faa4e36**: Low-confidence finding requires review
- **oq_mn_7cc96be3**: Low-confidence finding requires review
- **oq_mn_bbdecf5a**: Low-confidence finding requires review
- **oq_mn_ac33bdee**: Low-confidence finding requires review
- **oq_mn_db7b80bc**: Low-confidence finding requires review
- **oq_mn_7540f505**: Low-confidence finding requires review
- **oq_mn_9d134584**: Low-confidence finding requires review
- **oq_mn_e09d1c03**: Low-confidence finding requires review
- **oq_mn_9a4b5d2b**: Low-confidence finding requires review
- **oq_mn_eb2793a1**: Low-confidence finding requires review
- **oq_mn_4bc40ebe**: Low-confidence finding requires review
- **oq_mn_67a18005**: Low-confidence finding requires review
- **oq_mn_401befc3**: Low-confidence finding requires review
- **oq_mn_8f7eb040**: Low-confidence finding requires review
- **oq_mn_6bba23c5**: Low-confidence finding requires review
- **oq_mn_c04fad01**: Low-confidence finding requires review
- **oq_mn_229d33d7**: Low-confidence finding requires review
- **oq_mn_3fb3d499**: Low-confidence finding requires review
- **oq_mn_cf62ed4c**: Low-confidence finding requires review
- **oq_mn_1cba8322**: Low-confidence finding requires review
- **oq_mn_c7f545f5**: Low-confidence finding requires review
- **oq_mn_758a5254**: Low-confidence finding requires review
- **oq_mn_89ddd957**: Low-confidence finding requires review
- **oq_mn_0c8ffc59**: Low-confidence finding requires review
- **oq_mn_b46f2463**: Low-confidence finding requires review
- **oq_mn_120daf3f**: Low-confidence finding requires review
- **oq_mn_8cbd651e**: Low-confidence finding requires review
- **oq_mn_180eb9d8**: Low-confidence finding requires review
- **oq_mn_9a99805b**: Low-confidence finding requires review
- **oq_mn_87c45a9f**: Low-confidence finding requires review
- **oq_mn_3f78df3f**: Low-confidence finding requires review
- **oq_mn_24472e28**: Low-confidence finding requires review
- **oq_mn_3f35eb5c**: Low-confidence finding requires review
- **oq_mn_6b37bdd8**: Low-confidence finding requires review
- **oq_mn_384ee022**: Low-confidence finding requires review
- **oq_mn_d5a241a0**: Low-confidence finding requires review
- **oq_mn_a3e4dfcb**: Low-confidence finding requires review
- **oq_mn_d2dce5f0**: Low-confidence finding requires review
- **oq_mn_faec8afa**: Low-confidence finding requires review
- **oq_mn_2110740c**: Low-confidence finding requires review
- **oq_mn_d4654aa3**: Low-confidence finding requires review
- **oq_mn_02c98349**: Low-confidence finding requires review
- **oq_mn_68487978**: Low-confidence finding requires review
- **oq_mn_c733c1e9**: Low-confidence finding requires review
- **oq_mn_fa5a13d2**: Low-confidence finding requires review
- **oq_mn_edb759b1**: Low-confidence finding requires review
- **oq_mn_17023cc8**: Low-confidence finding requires review
- **oq_mn_8aa062d7**: Low-confidence finding requires review
- **oq_mn_5fb02e00**: Low-confidence finding requires review
- **oq_mn_ac32bdc3**: Low-confidence finding requires review
- **oq_mn_be78a3e4**: Low-confidence finding requires review
- **oq_mn_48890a61**: Low-confidence finding requires review
- **oq_mn_0bb6fc19**: Low-confidence finding requires review
- **oq_mn_eba21def**: Low-confidence finding requires review
- **oq_mn_f96c1809**: Low-confidence finding requires review
- **oq_mn_5e3508cf**: Low-confidence finding requires review
- **oq_mn_cd4e3636**: Low-confidence finding requires review
- **oq_mn_3017e45e**: Low-confidence finding requires review
- **oq_mn_a079c593**: Low-confidence finding requires review
- **oq_mn_59b2521e**: Low-confidence finding requires review
- **oq_mn_82e16784**: Low-confidence finding requires review
- **oq_mn_792ef424**: Low-confidence finding requires review
- **oq_mn_7ba571ac**: Low-confidence finding requires review
- **oq_mn_a3cacac2**: Low-confidence finding requires review
- **oq_mn_d87a451c**: Low-confidence finding requires review
- **oq_mn_4219dfff**: Low-confidence finding requires review
- **oq_mn_1dff00ed**: Low-confidence finding requires review
- **oq_mn_c7e8651a**: Low-confidence finding requires review
- **oq_mn_6acb425d**: Low-confidence finding requires review
- **oq_mn_40112abb**: Low-confidence finding requires review
- **oq_mn_fb9fb15d**: Low-confidence finding requires review
- **oq_mn_2aaed1de**: Low-confidence finding requires review
- **oq_mn_a02cfb8d**: Low-confidence finding requires review
- **oq_mn_3221f35f**: Low-confidence finding requires review
- **oq_mn_f6ca5099**: Low-confidence finding requires review
- **oq_mn_15b609f8**: Low-confidence finding requires review
- **oq_mn_578def09**: Low-confidence finding requires review
- **oq_mn_9740d073**: Low-confidence finding requires review
- **oq_mn_98c02549**: Low-confidence finding requires review
- **oq_mn_3de90b53**: Low-confidence finding requires review
- **oq_mn_daab4d3d**: Low-confidence finding requires review
- **oq_mn_cdced6e4**: Low-confidence finding requires review
- **oq_mn_05163458**: Low-confidence finding requires review
- **oq_mn_a0157737**: Low-confidence finding requires review
- **oq_mn_bb4530a1**: Low-confidence finding requires review
- **oq_mn_7f756f71**: Low-confidence finding requires review
- **oq_mn_ba059c3d**: Low-confidence finding requires review
- **oq_mn_a91042b2**: Low-confidence finding requires review
- **oq_mn_65315755**: Low-confidence finding requires review
- **oq_mn_562d722c**: Low-confidence finding requires review
- **oq_mn_7617fabc**: Low-confidence finding requires review
- **oq_mn_93c3668b**: Low-confidence finding requires review
- **oq_mn_f4cac72a**: Low-confidence finding requires review
- **oq_mn_347dc9db**: Low-confidence finding requires review
- **oq_mn_1669d71a**: Low-confidence finding requires review
- **oq_mn_b0a75f77**: Low-confidence finding requires review
- **oq_mn_af533beb**: Low-confidence finding requires review
- **oq_mn_c65dcbed**: Low-confidence finding requires review
- **oq_mn_ffc2d274**: Low-confidence finding requires review
- **oq_mn_cd7988f2**: Low-confidence finding requires review
- **oq_mn_59c7c6cc**: Low-confidence finding requires review
- **oq_mn_ca6dd911**: Low-confidence finding requires review
- **oq_mn_59a42b53**: Low-confidence finding requires review
- **oq_mn_b73b9458**: Low-confidence finding requires review
- **oq_mn_38ac540a**: Low-confidence finding requires review
- **oq_mn_5b675b41**: Low-confidence finding requires review
- **oq_mn_5bf75d03**: Low-confidence finding requires review
- **oq_mn_586a1b35**: Low-confidence finding requires review
- **oq_mn_2ceded61**: Low-confidence finding requires review
- **oq_mn_d7d3a10b**: Low-confidence finding requires review
- **oq_mn_75fd28fb**: Low-confidence finding requires review
- **oq_mn_17b9256e**: Low-confidence finding requires review
- **oq_mn_1536c8e4**: Low-confidence finding requires review
- **oq_mn_b145f061**: Low-confidence finding requires review
- **oq_mn_6eb42bed**: Low-confidence finding requires review
- **oq_mn_54d4dd7c**: Low-confidence finding requires review
- **oq_mn_77e637ff**: Low-confidence finding requires review
- **oq_mn_ef97cb1b**: Low-confidence finding requires review
- **oq_mn_c6523b2c**: Low-confidence finding requires review
- **oq_mn_f4202ede**: Low-confidence finding requires review
- **oq_mn_1c1a7c28**: Low-confidence finding requires review
- **oq_mn_f150bf62**: Low-confidence finding requires review
- **oq_mn_1ffe41e1**: Low-confidence finding requires review
- **oq_mn_59050b1f**: Low-confidence finding requires review
- **oq_mn_a1e41419**: Low-confidence finding requires review
- **oq_mn_297d4172**: Low-confidence finding requires review
- **oq_mn_dda26fee**: Low-confidence finding requires review
- **oq_mn_e3b11c33**: Low-confidence finding requires review
- **oq_mn_896eccb0**: Low-confidence finding requires review
- **oq_mn_472bf659**: Low-confidence finding requires review
- **oq_mn_92eb451b**: Low-confidence finding requires review
- **oq_mn_cb1e1b24**: Low-confidence finding requires review
- **oq_mn_8e2c84d9**: Low-confidence finding requires review
- **oq_mn_eb981a39**: Low-confidence finding requires review
- **oq_mn_114b2963**: Low-confidence finding requires review
- **oq_mn_b860848e**: Low-confidence finding requires review
- **oq_mn_ddc3fa28**: Low-confidence finding requires review
- **oq_mn_411279a3**: Low-confidence finding requires review
- **oq_mn_f2c8e22a**: Low-confidence finding requires review
- **oq_mn_2cd111d2**: Low-confidence finding requires review
- **oq_mn_8362d41e**: Low-confidence finding requires review
- **oq_mn_5f91d3e1**: Low-confidence finding requires review
- **oq_mn_41c8a1c5**: Low-confidence finding requires review
- **oq_mn_89182d35**: Low-confidence finding requires review
- **oq_mn_0b4acf85**: Low-confidence finding requires review
- **oq_mn_037875ea**: Low-confidence finding requires review
- **oq_mn_7e35a084**: Low-confidence finding requires review
- **oq_mn_0eb5387a**: Low-confidence finding requires review
- **oq_mn_fce7ed28**: Low-confidence finding requires review
- **oq_mn_1001c21e**: Low-confidence finding requires review
- **oq_mn_b89cc170**: Low-confidence finding requires review
- **oq_mn_ae971777**: Low-confidence finding requires review
- **oq_mn_6a5cf54b**: Low-confidence finding requires review
- **oq_mn_bfec8c7c**: Low-confidence finding requires review
- **oq_mn_1ab7bfa3**: Low-confidence finding requires review
- **oq_mn_539f4cec**: Low-confidence finding requires review
- **oq_mn_14750e65**: Low-confidence finding requires review
- **oq_mn_d04d0b6c**: Low-confidence finding requires review
- **oq_mn_d7b00620**: Low-confidence finding requires review
- **oq_mn_651cbc4e**: Low-confidence finding requires review
- **oq_mn_9bc1067b**: Low-confidence finding requires review
- **oq_mn_d5c07105**: Low-confidence finding requires review
- **oq_mn_ca16971e**: Low-confidence finding requires review
- **oq_mn_f00a3dc0**: Low-confidence finding requires review
- **oq_mn_401ac4c0**: Low-confidence finding requires review
- **oq_mn_69ab8c6b**: Low-confidence finding requires review
- **oq_mn_38c068f9**: Low-confidence finding requires review
- **oq_mn_6916c0af**: Low-confidence finding requires review
- **oq_mn_69a2bddf**: Low-confidence finding requires review
- **oq_mn_249bf8af**: Low-confidence finding requires review
- **oq_mn_db433f55**: Low-confidence finding requires review
- **oq_mn_a2efbaf2**: Low-confidence finding requires review
- **oq_mn_5d9b0b15**: Low-confidence finding requires review
- **oq_mn_32559dfb**: Low-confidence finding requires review
- **oq_mn_8bf98596**: Low-confidence finding requires review
- **oq_mn_8163a3e8**: Low-confidence finding requires review
- **oq_mn_0d5ceb6d**: Low-confidence finding requires review
- **oq_mn_a9fcace6**: Low-confidence finding requires review
- **oq_mn_dc785240**: Low-confidence finding requires review
- **oq_mn_646aaf52**: Low-confidence finding requires review
- **oq_mn_36f2264a**: Low-confidence finding requires review
- **oq_mn_100be2a2**: Low-confidence finding requires review
- **oq_mn_df6d4c9b**: Low-confidence finding requires review
- **oq_mn_d9e26fb2**: Low-confidence finding requires review
- **oq_mn_d4322e2c**: Low-confidence finding requires review
- **oq_mn_ff38ab98**: Low-confidence finding requires review
- **oq_mn_e3b85a1c**: Low-confidence finding requires review
- **oq_mn_b74634d3**: Low-confidence finding requires review
- **oq_mn_1fdc4ce0**: Low-confidence finding requires review
- **oq_mn_d5a6d534**: Low-confidence finding requires review
- **oq_mn_0ca1aae8**: Low-confidence finding requires review
- **oq_mn_b57f08ac**: Low-confidence finding requires review
- **oq_mn_0f4923b7**: Low-confidence finding requires review
- **oq_mn_a9ce1312**: Low-confidence finding requires review
- **oq_mn_dc5fa196**: Low-confidence finding requires review
- **oq_mn_b502c6b1**: Low-confidence finding requires review
- **oq_mn_0252a5d9**: Low-confidence finding requires review
- **oq_mn_159712a5**: Low-confidence finding requires review
- **oq_mn_766a46fd**: Low-confidence finding requires review
- **oq_mn_d2e511c0**: Low-confidence finding requires review
- **oq_mn_6a76a68c**: Low-confidence finding requires review
- **oq_mn_91bef210**: Low-confidence finding requires review
- **oq_mn_3afb0653**: Low-confidence finding requires review
- **oq_mn_3ebfac64**: Low-confidence finding requires review
- **oq_mn_92e11c2f**: Low-confidence finding requires review
- **oq_mn_53a359fd**: Low-confidence finding requires review
- **oq_mn_b4dd5259**: Low-confidence finding requires review
- **oq_mn_2d2831b1**: Low-confidence finding requires review
- **oq_mn_768b9dfd**: Low-confidence finding requires review
- **oq_mn_84580c0d**: Low-confidence finding requires review
- **oq_mn_8e96f9ef**: Low-confidence finding requires review
- **oq_mn_000a12ab**: Low-confidence finding requires review
- **oq_mn_66d513d2**: Low-confidence finding requires review
- **oq_mn_d4fb7933**: Low-confidence finding requires review
- **oq_mn_684a78b6**: Low-confidence finding requires review
- **oq_mn_71e1540e**: Low-confidence finding requires review
- **oq_mn_f88c1186**: Low-confidence finding requires review
- **oq_mn_0b780ca2**: Low-confidence finding requires review
- **oq_mn_c873211a**: Low-confidence finding requires review
- **oq_mn_0484b13f**: Low-confidence finding requires review
- **oq_mn_095a7fb1**: Low-confidence finding requires review
- **oq_mn_e4cb3a30**: Low-confidence finding requires review
- **oq_mn_c32e6033**: Low-confidence finding requires review
- **oq_mn_608ffef5**: Low-confidence finding requires review
- **oq_mn_32a1094f**: Low-confidence finding requires review
- **oq_mn_9878d798**: Low-confidence finding requires review
- **oq_mn_c8039723**: Low-confidence finding requires review
- **oq_mn_e2c08eca**: Low-confidence finding requires review
- **oq_mn_c9a2650b**: Low-confidence finding requires review
- **oq_mn_644f3f9e**: Low-confidence finding requires review
- **oq_mn_0dcd27ef**: Low-confidence finding requires review
- **oq_mn_326e07b7**: Low-confidence finding requires review
- **oq_mn_66646e81**: Low-confidence finding requires review
- **oq_mn_51b3e6f6**: Low-confidence finding requires review
- **oq_mn_c5d6564a**: Low-confidence finding requires review
- **oq_mn_f5ecf9fe**: Low-confidence finding requires review
- **oq_mn_c852e03f**: Low-confidence finding requires review
- **oq_mn_8387f964**: Low-confidence finding requires review
- **oq_mn_6c538f00**: Low-confidence finding requires review
- **oq_mn_d9bbe233**: Low-confidence finding requires review
- **oq_mn_f9c52ccc**: Low-confidence finding requires review
- **oq_mn_25bf56c8**: Low-confidence finding requires review
- **oq_mn_72791106**: Low-confidence finding requires review
- **oq_mn_fa9a0a24**: Low-confidence finding requires review
- **oq_mn_e8fe15f3**: Low-confidence finding requires review
- **oq_mn_603e933a**: Low-confidence finding requires review
- **oq_mn_0ef52689**: Low-confidence finding requires review
- **oq_mn_6e6237b4**: Low-confidence finding requires review
- **oq_mn_78ed5139**: Low-confidence finding requires review
- **oq_mn_3c961ef3**: Low-confidence finding requires review
- **oq_mn_7ee6eb1b**: Low-confidence finding requires review
- **oq_mn_460b169b**: Low-confidence finding requires review
- **oq_mn_89b86130**: Low-confidence finding requires review
- **oq_mn_3f088db5**: Low-confidence finding requires review
- **oq_mn_9c6fc99d**: Low-confidence finding requires review
- **oq_mn_f46e2e94**: Low-confidence finding requires review
- **oq_mn_8914090e**: Low-confidence finding requires review
- **oq_mn_f592f758**: Low-confidence finding requires review
- **oq_mn_5eb0b86e**: Low-confidence finding requires review
- **oq_mn_0bae10a7**: Low-confidence finding requires review
- **oq_mn_6b97cd53**: Low-confidence finding requires review
- **oq_mn_74767e10**: Low-confidence finding requires review
- **oq_mn_d5cd4219**: Low-confidence finding requires review
- **oq_mn_7621ca65**: Low-confidence finding requires review
- **oq_mn_c8f1994f**: Low-confidence finding requires review
- **oq_mn_78f57c47**: Low-confidence finding requires review
- **oq_mn_e3f5ba28**: Low-confidence finding requires review
- **oq_mn_dc56f38f**: Low-confidence finding requires review
- **oq_mn_69712112**: Low-confidence finding requires review
- **oq_mn_c611ea24**: Low-confidence finding requires review
- **oq_mn_6b58f82c**: Low-confidence finding requires review
- **oq_mn_90e0df16**: Low-confidence finding requires review
- **oq_mn_3ed02b49**: Low-confidence finding requires review
- **oq_mn_ec5f96a4**: Low-confidence finding requires review
- **oq_mn_c91989fc**: Low-confidence finding requires review
- **oq_mn_6648a0cc**: Low-confidence finding requires review
- **oq_mn_f0c00781**: Low-confidence finding requires review
- **oq_mn_db865342**: Low-confidence finding requires review
- **oq_mn_9182247e**: Low-confidence finding requires review
- **oq_mn_27688589**: Low-confidence finding requires review
- **oq_mn_6fd8c161**: Low-confidence finding requires review
- **oq_mn_4d3156d3**: Low-confidence finding requires review
- **oq_mn_4964a4f5**: Low-confidence finding requires review
- **oq_mn_d7ea63ed**: Low-confidence finding requires review
- **oq_mn_c5bc5829**: Low-confidence finding requires review
- **oq_mn_ad669523**: Low-confidence finding requires review
- **oq_mn_926563ab**: Low-confidence finding requires review
- **oq_mn_45152f22**: Low-confidence finding requires review
- **oq_mn_dd32047b**: Low-confidence finding requires review
- **oq_mn_ec3c479e**: Low-confidence finding requires review
- **oq_mn_dd2c5c7f**: Low-confidence finding requires review
- **oq_mn_7448b377**: Low-confidence finding requires review
- **oq_mn_07d33e24**: Low-confidence finding requires review
- **oq_mn_f25d3bea**: Low-confidence finding requires review
- **oq_mn_7ad2c9fc**: Low-confidence finding requires review
- **oq_mn_01402d0e**: Low-confidence finding requires review
- **oq_mn_f0c46bd1**: Low-confidence finding requires review
- **oq_mn_cf9541bf**: Low-confidence finding requires review
- **oq_mn_77f7fc42**: Low-confidence finding requires review
- **oq_mn_31669b97**: Low-confidence finding requires review
- **oq_mn_e357b4e7**: Low-confidence finding requires review
- **oq_mn_82c87c08**: Low-confidence finding requires review
- **oq_mn_960dae65**: Low-confidence finding requires review
- **oq_mn_c5c1dd95**: Low-confidence finding requires review
- **oq_mn_ad23b509**: Low-confidence finding requires review
- **oq_mn_3a64dc82**: Low-confidence finding requires review
- **oq_mn_2e248357**: Low-confidence finding requires review
- **oq_mn_0880be15**: Low-confidence finding requires review
- **oq_mn_fa6aa96b**: Low-confidence finding requires review
- **oq_mn_ec79763e**: Low-confidence finding requires review
- **oq_mn_b5f1027d**: Low-confidence finding requires review
- **oq_mn_003cfc81**: Low-confidence finding requires review
- **oq_mn_9d41c49a**: Low-confidence finding requires review
- **oq_mn_ca0421b1**: Low-confidence finding requires review
- **oq_mn_e0c0ba09**: Low-confidence finding requires review
- **oq_mn_1d2fe18f**: Low-confidence finding requires review
- **oq_mn_06edfe2c**: Low-confidence finding requires review
- **oq_mn_73f650a9**: Low-confidence finding requires review
- **oq_mn_e0c92d6f**: Low-confidence finding requires review
- **oq_mn_909c38fe**: Low-confidence finding requires review
- **oq_mn_73b076af**: Low-confidence finding requires review
- **oq_mn_b4de2be3**: Low-confidence finding requires review
- **oq_mn_e3388315**: Low-confidence finding requires review
- **oq_mn_530ccd72**: Low-confidence finding requires review
- **oq_mn_f4aaa002**: Low-confidence finding requires review
- **oq_mn_fe46218b**: Low-confidence finding requires review
- **oq_mn_383d4958**: Low-confidence finding requires review
- **oq_mn_31fe027d**: Low-confidence finding requires review
- **oq_mn_e736875f**: Low-confidence finding requires review
- **oq_mn_21a9b36c**: Low-confidence finding requires review
- **oq_mn_d0a48bc3**: Low-confidence finding requires review
- **oq_mn_bc2843e9**: Low-confidence finding requires review
- **oq_mn_182a7ccb**: Low-confidence finding requires review
- **oq_mn_d5bceefe**: Low-confidence finding requires review
- **oq_mn_436ec5c8**: Low-confidence finding requires review
- **oq_mn_ebdc275d**: Low-confidence finding requires review
- **oq_mn_27d1aedf**: Low-confidence finding requires review
- **oq_mn_84bf40a5**: Low-confidence finding requires review
- **oq_mn_63b2cb60**: Low-confidence finding requires review
- **oq_mn_30ccce9a**: Low-confidence finding requires review
- **oq_mn_6c15c358**: Low-confidence finding requires review
- **oq_mn_405d0f17**: Low-confidence finding requires review
- **oq_mn_b82edd2a**: Low-confidence finding requires review
- **oq_mn_2632088d**: Low-confidence finding requires review
- **oq_mn_6440c8a3**: Low-confidence finding requires review
- **oq_mn_7aa52126**: Low-confidence finding requires review
- **oq_mn_79ba5a7c**: Low-confidence finding requires review
- **oq_mn_e9ddc631**: Low-confidence finding requires review
- **oq_mn_f6fe3671**: Low-confidence finding requires review
- **oq_mn_093107fe**: Low-confidence finding requires review
- **oq_mn_83685e5e**: Low-confidence finding requires review
- **oq_mn_9355b6b2**: Low-confidence finding requires review
- **oq_mn_529696bc**: Low-confidence finding requires review
- **oq_mn_1ce32b7e**: Low-confidence finding requires review
- **oq_mn_e02d109c**: Low-confidence finding requires review
- **oq_mn_7ac6102a**: Low-confidence finding requires review
- **oq_mn_723df36b**: Low-confidence finding requires review
- **oq_mn_43b59a30**: Low-confidence finding requires review
- **oq_mn_67a6200d**: Low-confidence finding requires review
- **oq_mn_5bbf4f47**: Low-confidence finding requires review
- **oq_mn_d785e544**: Low-confidence finding requires review
- **oq_mn_1b89044e**: Low-confidence finding requires review
- **oq_mn_55acf7e8**: Low-confidence finding requires review
- **oq_mn_d8471a01**: Low-confidence finding requires review
- **oq_mn_992818e0**: Low-confidence finding requires review
- **oq_mn_55d3a420**: Low-confidence finding requires review
- **oq_mn_fcb383f9**: Low-confidence finding requires review
- **oq_mn_9acd1811**: Low-confidence finding requires review
- **oq_mn_8fa863d4**: Low-confidence finding requires review
- **oq_mn_ec625f02**: Low-confidence finding requires review
- **oq_mn_eb3e88ac**: Low-confidence finding requires review
- **oq_mn_f1351149**: Low-confidence finding requires review
- **oq_mn_04f03344**: Low-confidence finding requires review
- **oq_mn_9a527954**: Low-confidence finding requires review
- **oq_mn_2a3538eb**: Low-confidence finding requires review
- **oq_mn_c6978cc6**: Low-confidence finding requires review
- **oq_mn_1b778871**: Low-confidence finding requires review
- **oq_mn_b67b7ca7**: Low-confidence finding requires review
- **oq_mn_3793de8c**: Low-confidence finding requires review
- **oq_mn_6112df7b**: Low-confidence finding requires review
- **oq_operational_frequency**: Confirm the pipeline execution frequency.
- **oq_operational_schedule_cron**: Confirm the scheduler cron expression or trigger pattern.
- **oq_operational_timezone**: Confirm the timezone used for scheduling and SLA measurement.
- **oq_operational_avg_runtime_minutes**: Confirm the current average runtime in minutes.
- **oq_operational_p99_runtime_minutes**: Confirm the P99 or worst-case runtime in minutes.
- **oq_operational_sla_minutes**: Confirm the SLA target in minutes.
- **oq_operational_daily_row_volume**: Confirm the expected daily row volume.
- **oq_operational_peak_row_volume**: Confirm the expected peak row volume.
- **oq_operational_concurrency_observed**: Confirm observed or expected concurrent pipeline runs.
- **oq_target_target_cloud**: Confirm the target cloud or data platform.
- **oq_target_target_runtime_preference**: Confirm the preferred target runtime for transformations.
- **oq_target_target_storage_preference**: Confirm the preferred target storage or warehouse layer.
- **oq_target_target_orchestrator_preference**: Confirm the preferred target orchestration service.
- **oq_target_raw_retention_days**: Confirm raw-zone retention in days.
- **oq_target_curated_retention_days**: Confirm curated-zone retention in days.
- **oq_target_archive_retention_days**: Confirm archive retention in days.
- **oq_target_purge_policy**: Confirm the data purge policy.

## 9. Agent 3 Consumption Guidance

| Area | Guidance |
|---|---|
| Target sizing | Do not finalise sizing until HITL supplies missing operational volume, runtime, SLA, frequency, and concurrency inputs. |
| Target platform | Confirm target platform and retention choices through HITL before future-state design. |
| Pattern mapping | Treat operation types and anti-patterns as target-design drivers, not just documentation notes. |
| Security | Use PII propagation and compliance context when selecting masking, IAM, and governance controls. |
| Approval dependency | Proceed only after the downstream orchestrator records HITL approval for open questions and low-confidence items. |

## 10. Traceability Matrix

| Generated Section | Generated Item | Triggered By Agent 1 Input | Source Reference | Confidence |
|---|---|---|---|---|
| 5. Business Constraints | BC-001 | analysis_package.business_rules[br_05834a65] | file_0641d2b21d62#L12600 | inferred |
| 5. Business Constraints | BC-002 | analysis_package.business_rules[br_1771a1ea] | file_69754c7fc329#L1600 | source_backed |
| 5. Business Constraints | BC-003 | analysis_package.business_rules[br_2b002b57] | file_0641d2b21d62#L14000 | source_backed |
| 5. Business Constraints | BC-004 | analysis_package.business_rules[br_3dc8be7d] | file_69754c7fc329#L6100 | source_backed |
| 5. Business Constraints | BC-005 | analysis_package.business_rules[br_5578ecc3] | file_69754c7fc329#L5600 | source_backed |
| 5. Business Constraints | BC-006 | analysis_package.business_rules[br_5a237c89] | file_0641d2b21d62#L11300 | source_backed |
| 5. Business Constraints | BC-007 | analysis_package.business_rules[br_7d70362b] | file_69754c7fc329#L6000 | source_backed |
| 5. Business Constraints | BC-008 | analysis_package.business_rules[br_8456ef17] | file_0641d2b21d62#L10200 | source_backed |
| 5. Business Constraints | BC-009 | analysis_package.business_rules[br_8b6ed00c] | file_0641d2b21d62#L15600 | source_backed |
| 5. Business Constraints | BC-010 | analysis_package.business_rules[br_8ff55f37] | file_69754c7fc329#L5700 | source_backed |
| 5. Business Constraints | BC-011 | analysis_package.business_rules[br_caed6206] | file_69754c7fc329 | source_backed |
| 5. Business Constraints | BC-012 | analysis_package.business_rules[br_e4a5c215] | file_0641d2b21d62#L11900 | source_backed |
| 5. Business Constraints | BC-013 | analysis_package.business_rules[br_ebb8f0fd] | file_69754c7fc329#L5500 | source_backed |
| 5. Business Constraints | BC-014 | analysis_package.business_rules[br_f1dca3e2] | file_0641d2b21d62#L11200 | source_backed |
| 5. Business Constraints | BC-015 | analysis_package.business_rules[br_f2d9e9bf] | file_0641d2b21d62#L15100 | source_backed |
| 2. Data Flow Narrative | narrative_step_1 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_aaed2cb98095#L1-L590 | High |
| 2. Data Flow Narrative | narrative_step_2 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_69754c7fc329#L83 | High |
| 2. Data Flow Narrative | narrative_step_3 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_0641d2b21d62#L137 | High |
| 2. Data Flow Narrative | narrative_step_4 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_0641d2b21d62#L153 | High |
| 2. Data Flow Narrative | narrative_step_5 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_0da16a2794d0#L1-L21 | High |
| 2. Data Flow Narrative | narrative_step_6 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_75db98a6498a#L1-L244 | High |
| 2. Data Flow Narrative | narrative_step_7 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_43e146e6c351#L1-L12 | High |
| 2. Data Flow Narrative | narrative_step_8 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_5c264ff31df1#L1-L590 | High |
| 2. Data Flow Narrative | narrative_step_9 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_45553eeee8c0#L1-L38 | High |
| 2. Data Flow Narrative | narrative_step_10 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_0d429d53f3f1#L1-L48 | High |
| 2. Data Flow Narrative | narrative_step_11 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_cdecaf688c42#L69 | High |
| 2. Data Flow Narrative | narrative_step_12 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_9e3a40d0080f#L37 | High |
| 2. Data Flow Narrative | narrative_step_13 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_62f2fb5baf46#L71 | High |
| 2. Data Flow Narrative | narrative_step_14 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_62f2fb5baf46#L74 | High |
| 2. Data Flow Narrative | narrative_step_15 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_62f2fb5baf46#L260 | High |
| 2. Data Flow Narrative | narrative_step_16 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_62f2fb5baf46#L266 | High |
| 2. Data Flow Narrative | narrative_step_17 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_0126c2e524a3#L1-L12 | High |
| 2. Data Flow Narrative | narrative_step_18 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_f32fc1950167#L69 | High |
| 2. Data Flow Narrative | narrative_step_19 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_f32fc1950167#L78 | High |
| 2. Data Flow Narrative | narrative_step_20 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_d5b9feae3668#L45 | High |
| 2. Data Flow Narrative | narrative_step_21 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_d43701a21d9e#L69 | High |
| 2. Data Flow Narrative | narrative_step_22 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_d43701a21d9e#L78 | High |
| 2. Data Flow Narrative | narrative_step_23 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_d43701a21d9e#L115 | High |
| 2. Data Flow Narrative | narrative_step_24 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_0dc7745466a6#L46 | High |
| 2. Data Flow Narrative | narrative_step_25 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_5bc4429ea585#L1-L28 | High |
| 2. Data Flow Narrative | narrative_step_26 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_d5207aaea0d6#L1-L89 | High |
| 2. Data Flow Narrative | narrative_step_27 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_cbf29e2fde4b#L1-L68 | High |
| 2. Data Flow Narrative | narrative_step_28 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_ad3c18030b35#L1-L93 | High |
| 2. Data Flow Narrative | narrative_step_29 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_d45aefb8fab3#L1-L12 | High |
| 2. Data Flow Narrative | narrative_step_30 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_4da1a01ec953#L1-L19 | High |
| 2. Data Flow Narrative | narrative_step_31 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_f850ab41f03b#L1-L6 | High |
| 2. Data Flow Narrative | narrative_step_32 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_8ec828716542#L1-L20 | High |
| 2. Data Flow Narrative | narrative_step_33 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_028891b03045#L1-L16 | High |
| 2. Data Flow Narrative | narrative_step_34 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_f2a858e6d2e8#L1-L6 | High |
| 2. Data Flow Narrative | narrative_step_35 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_92d2843a3587#L21 | High |
| 2. Data Flow Narrative | narrative_step_36 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_b868589c06c9#L1-L29 | High |
| 2. Data Flow Narrative | narrative_step_37 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_793feb1105d7#L11 | High |
| 2. Data Flow Narrative | narrative_step_38 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_2a73b81f3629#L14 | High |
| 2. Data Flow Narrative | narrative_step_39 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_2a73b81f3629#L13-L14 | High |
| 2. Data Flow Narrative | narrative_step_40 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_2a73b81f3629#L18 | High |
| 2. Data Flow Narrative | narrative_step_41 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_2a73b81f3629#L17-L18 | High |
| 2. Data Flow Narrative | narrative_step_42 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_020ae1f45c65#L32 | High |
| 2. Data Flow Narrative | narrative_step_43 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_020ae1f45c65#L34 | High |
| 2. Data Flow Narrative | narrative_step_44 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_020ae1f45c65#L54 | High |
| 2. Data Flow Narrative | narrative_step_45 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_020ae1f45c65#L109 | High |
| 2. Data Flow Narrative | narrative_step_46 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_3dcb8943bad0#L34 | High |
| 2. Data Flow Narrative | narrative_step_47 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_3dcb8943bad0#L50 | High |
| 2. Data Flow Narrative | narrative_step_48 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_3dcb8943bad0#L80 | High |
| 2. Data Flow Narrative | narrative_step_49 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_3dcb8943bad0#L101 | High |
| 2. Data Flow Narrative | narrative_step_50 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L20 | High |
| 2. Data Flow Narrative | narrative_step_51 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L24 | High |
| 2. Data Flow Narrative | narrative_step_52 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L31 | High |
| 2. Data Flow Narrative | narrative_step_53 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L35 | High |
| 2. Data Flow Narrative | narrative_step_54 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L40 | High |
| 2. Data Flow Narrative | narrative_step_55 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_94aa5d5a6aa9#L46 | High |
| 2. Data Flow Narrative | narrative_step_56 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_c39d40e1a7d0#L8 | High |
| 2. Data Flow Narrative | narrative_step_57 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_c39d40e1a7d0#L12 | High |
| 2. Data Flow Narrative | narrative_step_58 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_c39d40e1a7d0#L27 | High |
| 2. Data Flow Narrative | narrative_step_59 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_c39d40e1a7d0#L31 | High |
| 2. Data Flow Narrative | narrative_step_60 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_c39d40e1a7d0#L40 | High |
| 2. Data Flow Narrative | narrative_step_61 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_c39d40e1a7d0#L44 | High |
| 2. Data Flow Narrative | narrative_step_62 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_3b180df6bbc7#L11 | High |
| 2. Data Flow Narrative | narrative_step_63 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_3b180df6bbc7#L16 | High |
| 2. Data Flow Narrative | narrative_step_64 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_3b180df6bbc7#L20 | High |
| 2. Data Flow Narrative | narrative_step_65 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_6d0ce50859a2#L11 | High |
| 2. Data Flow Narrative | narrative_step_66 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_6d0ce50859a2#L16 | High |
| 2. Data Flow Narrative | narrative_step_67 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_6d0ce50859a2#L20 | High |
| 2. Data Flow Narrative | narrative_step_68 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L32 | High |
| 2. Data Flow Narrative | narrative_step_69 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L48 | High |
| 2. Data Flow Narrative | narrative_step_70 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L64 | High |
| 2. Data Flow Narrative | narrative_step_71 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L75 | High |
| 2. Data Flow Narrative | narrative_step_72 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L84 | High |
| 2. Data Flow Narrative | narrative_step_73 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L89 | High |
| 2. Data Flow Narrative | narrative_step_74 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L94 | High |
| 2. Data Flow Narrative | narrative_step_75 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L104 | High |
| 2. Data Flow Narrative | narrative_step_76 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L115 | High |
| 2. Data Flow Narrative | narrative_step_77 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L123 | High |
| 2. Data Flow Narrative | narrative_step_78 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L130 | High |
| 2. Data Flow Narrative | narrative_step_79 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_041e868ae8a4#L133 | High |
| 2. Data Flow Narrative | narrative_step_80 | functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[] | file_6e8508c1d587#L15 | High |
| 8. Open Questions for Stakeholder Review | oq_br_d3ff5d4e | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_73656cae | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_75db652b | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_9a638e87 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_820bec73 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_d7493ee9 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_721b09c1 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_0209aead | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_bc575645 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_56a1751a | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_3bd2122f | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_59290580 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_70094727 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_da0181f0 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_f860cf85 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_ba55f0a3 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_9958f2e2 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_554e29bf | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_912e036f | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_fbadb04b | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_c6f56422 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_7933a389 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_9be1fa63 | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_423fce7f | analysis_package.open_questions[] | _n/a_ | High |
| 8. Open Questions for Stakeholder Review | oq_br_9b4297ad | analysis_package.open_questions[] | _n/a_ | High |

_Traceability note: 1093 additional functional traceability rows are available in metadata_sidecar.json._

