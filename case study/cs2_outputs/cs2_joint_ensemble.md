# Case Study 2 joint Monte Carlo ensemble (10,000 iterations, 12 seeded chunks)

Type 1a inventory 300 components x leak frequency 0.02; flyover PRE duration median 1711 h [1168, 2642].

| variant                                                                                                              |   total_t |   lo_t |    hi_t |   mean_t |   rel_width |   measured_t |   ue1_t |   ue2_t |   sum_of_component_medians_t |   corr_measured_ue2 |   change_pct |
|:---------------------------------------------------------------------------------------------------------------------|----------:|-------:|--------:|---------:|------------:|-------------:|--------:|--------:|-----------------------------:|--------------------:|-------------:|
| A. Headline: joint ensemble (uncertainty = 95 % half-width, independent errors)                                      |    511.72 | 250.28 |  904.74 |   522.61 |        1.28 |       287.65 |    7.61 |  230.08 |                       525.34 |                0.32 |         0    |
| A'. Same draws, Eqs. S8-S11 (former Eqs. 10-13; sum of component medians, quadrature bounds)                         |    525.34 | 296.34 |  848.06 |   nan    |        1.05 |       nan    |  nan    |  nan    |                       nan    |              nan    |         2.66 |
| B. Rate uncertainty = relative standard deviation                                                                    |    509.36 | 243.17 |  939.44 |   526.4  |        1.37 |       286.42 |    7.58 |  229.06 |                       523.06 |                0.34 |        -0.46 |
| C. Shared CMS calibration error, rho = 0.5                                                                           |    513.36 | 247.98 |  896.7  |   524.06 |        1.26 |       288.33 |    7.58 |  231.62 |                       527.54 |                0.32 |         0.32 |
| D. Shared CMS calibration error, rho = 1 (fully systematic)                                                          |    513.86 | 248.19 |  905.4  |   525.8  |        1.28 |       288.13 |    7.64 |  232.77 |                       528.54 |                0.33 |         0.42 |
| E. Flyover error shared by its three passes (25 % on the merged event)                                               |    506.55 | 244.94 |  933.62 |   522.93 |        1.36 |       285.94 |    7.61 |  226.42 |                       519.97 |                0.35 |        -1.01 |
| F. CMS duration factor 95 % range 0.4-2.5x (lognormal-equivalent, Section S10)                                       |    512.18 | 250.69 |  905.85 |   523.15 |        1.28 |       288.25 |    7.59 |  230.3  |                       526.14 |                0.32 |         0.09 |
| G. No resampling of events (no parameter uncertainty in Type 2)                                                      |    508.72 | 247.7  |  903.78 |   522.52 |        1.29 |       287.2  |    7.59 |  229.94 |                       524.73 |                0.33 |        -0.59 |
| H. Type 2 classes by observation kind (CMS / flyover / operational)                                                  |    516.51 | 250.68 |  908.26 |   527.37 |        1.27 |       288.85 |    7.66 |  232.5  |                       529.02 |                0.31 |         0.94 |
| I. Leak frequency x0.5 (Type 1a)                                                                                     |    509.48 | 248.99 |  902.28 |   520.26 |        1.28 |       287.65 |    6.35 |  228.77 |                       522.77 |                0.32 |        -0.44 |
| J. Leak frequency x2 (Type 1a)                                                                                       |    515.13 | 253.32 |  907.08 |   526.26 |        1.27 |       287.65 |    9.62 |  231.34 |                       528.61 |                0.32 |         0.67 |
| K. Inventory 1,000 components (Type 1a)                                                                              |    519.07 | 256.86 |  911.99 |   529.92 |        1.26 |       287.65 |   11.5  |  232.48 |                       531.63 |                0.32 |         1.44 |
| L. No Horvitz-Thompson correction (Type 1a only)                                                                     |    505.04 | 239.8  |  903.75 |   515.59 |        1.31 |       287.59 |    2.4  |  225.85 |                       515.84 |                0.33 |        -1.3  |
| N. Structural: pooled independent Weibull Type 2 (v1.0 sampling) with the corrected Type 1                           |    606.45 | 310.99 | 2567.21 |   836.24 |        3.72 |       288.99 |    7.6  |  302.21 |                       598.8  |                0.06 |        18.51 |
| O. Structural: facility flyover PRE not extrapolated (Type 2 from CMS and operational classes only)                  |    323.2  | 232.36 |  476.98 |   332.16 |        0.76 |       288.66 |    7.62 |   24.99 |                       321.27 |                0.01 |       -36.84 |
| P. Structural: CMS record ends with its last alarm (30 April); CMS classes and Type 1 extrapolated over May-December |    551.8  | 288.18 |  945.62 |   564.58 |        1.19 |       288.06 |    6.4  |  273.72 |                       568.18 |                0.32 |         7.83 |
| Q. Qube MDL of 2 kg/h read as the rate of 90 % of the POD plateau (half-plateau rate 0.2 kg/h)                       |    507.33 | 243.34 |  898.32 |   517.35 |        1.29 |       286.07 |    3.7  |  229.4  |                       519.18 |                0.33 |        -0.86 |
| M. v1.0 terms in the joint ensemble (generic Type 1 prior, flat POD, pooled Weibull Type 2)                          |    701    | 362.19 | 2594.18 |   902.57 |        3.18 |       287.98 |   70.71 |  293.07 |                       651.76 |                0.04 |        36.99 |
| Published v1.0 (Section 3.2): component medians, quadrature                                                          |    804.61 | 514.29 | 1864.85 |   nan    |        1.68 |       nan    |  nan    |  nan    |                       nan    |              nan    |        57.24 |

## Monte Carlo convergence (headline)

|   iterations |   total_t |    lo_t |    hi_t |   mc_sd_median_t |   mc_sd_lo_t |   mc_sd_hi_t |   seconds_per_run |
|-------------:|----------:|--------:|--------:|-----------------:|-------------:|-------------:|------------------:|
|         1000 |   514.423 | 251.255 | 897.371 |            7.499 |        3.649 |       15.112 |             0.431 |
|         2000 |   513.588 | 252.568 | 905.488 |            5.636 |        2.218 |       12.862 |             0.739 |
|         5000 |   512.741 | 250.479 | 904.135 |            4.091 |        1.221 |       11.599 |             1.639 |
|        10000 |   512.562 | 250.126 | 908.27  |            1.497 |        1.128 |        5.123 |             2.814 |
|        20000 |   513.102 | 249.647 | 906.151 |            1.497 |        0.901 |        3.314 |             5.949 |

Run: 150 s, arm64, 12 cores.
