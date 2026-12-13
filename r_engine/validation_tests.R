# validation_tests.R — Model validation, ground-truth recovery, and reference checks
# Owner: M9 [Omar Tarek] (Quality Assurance, Validation & Reproducibility)
#
# Primary contract function (called by backend/r_engine/r_runner.py and direct R callers):
#   validate_model(model, reference_data = NULL, truth = NULL, tolerance = 0.1, data = NULL)
#
# Arguments:
#   model          : fitted `lm` model object.
#   reference_data : reference data.frame (optional alias `data` accepted for r_runner.py).
#   truth          : named list (or named numeric vector) of true coefficients matching
#                    names(coef(model)), e.g. list(`(Intercept)` = 25, Packet_Rate = 0.05).
#   tolerance      : positive numeric relative error threshold (e.g. 0.10 = 10%);
#                    used as absolute error tolerance when the expected true value is 0.
#
# Returns:
#   list(checks = data.frame(check, expected, actual, tolerance, passed), passed = logical)
#
# Additional QA helpers (no side effects on source()):
#   - validate_reference_calculations(data, reference_values, tolerance = 1e-6)
#   - validate_simulator_ground_truth(data, normalization_scales, model_spec, tolerance = 0.10)
#   - run_validation_suite(...)
#
# Standalone CLI execution:
#   Rscript r_engine/validation_tests.R

.is_within_tolerance <- function(actual, expected, tolerance) {
  if (!is.finite(actual) || !is.finite(expected)) return(FALSE)
  allowed <- if (expected != 0) tolerance * abs(expected) else tolerance
  abs(actual - expected) <= allowed
}

.check_row <- function(check, expected = NA_real_, actual = NA_real_,
                       tolerance = NA_real_, passed = FALSE) {
  data.frame(
    check = as.character(check),
    expected = as.numeric(expected),
    actual = as.numeric(actual),
    tolerance = as.numeric(tolerance),
    passed = isTRUE(passed),
    stringsAsFactors = FALSE
  )
}

validate_model <- function(model, reference_data = NULL, truth = NULL,
                           tolerance = 0.1, data = NULL) {
  if (!inherits(model, "lm")) {
    stop("`model` must be a fitted lm model")
  }
  if (is.null(reference_data)) {
    reference_data <- data
  }
  if (!is.data.frame(reference_data)) {
    stop("`reference_data` must be a data frame")
  }
  if (is.numeric(truth) && !is.null(names(truth))) {
    truth <- as.list(truth)
  }
  if (!is.list(truth) || length(truth) == 0 || is.null(names(truth)) ||
      any(trimws(names(truth)) == "")) {
    stop("`truth` must be a non-empty named list of true coefficient values")
  }
  tolerance <- suppressWarnings(as.numeric(tolerance))
  if (length(tolerance) != 1 || !is.finite(tolerance) || tolerance <= 0) {
    stop("`tolerance` must be a positive number")
  }

  form <- stats::formula(model)
  needed <- all.vars(form)
  has_vars <- all(needed %in% names(reference_data))
  has_rows <- nrow(reference_data) >= 1L

  rows <- list(
    .check_row(
      check = "reference data has every model variable",
      expected = length(needed),
      actual = sum(needed %in% names(reference_data)),
      tolerance = 0,
      passed = has_vars
    ),
    .check_row(
      check = "reference data has at least one row",
      expected = 1,
      actual = nrow(reference_data),
      tolerance = NA_real_,
      passed = has_rows
    )
  )

  # Verify the fitted model produces finite predictions on the reference dataset
  if (has_vars && has_rows) {
    preds <- tryCatch(
      suppressWarnings(as.numeric(stats::predict(model, newdata = reference_data))),
      error = function(e) rep(NA_real_, nrow(reference_data))
    )
    finite_count <- sum(is.finite(preds))
    rows[[length(rows) + 1L]] <- .check_row(
      check = "reference predictions are finite",
      expected = nrow(reference_data),
      actual = finite_count,
      tolerance = 0,
      passed = (length(preds) == nrow(reference_data)) && (finite_count == nrow(reference_data))
    )
  } else {
    rows[[length(rows) + 1L]] <- .check_row(
      check = "reference predictions are finite",
      expected = nrow(reference_data),
      actual = 0,
      tolerance = 0,
      passed = FALSE
    )
  }

  est <- stats::coef(model)
  for (term in names(truth)) {
    expected <- suppressWarnings(as.numeric(truth[[term]]))
    if (length(expected) != 1L) expected <- NA_real_
    actual <- if (term %in% names(est)) unname(as.numeric(est[[term]])) else NA_real_
    ok <- .is_within_tolerance(actual, expected, tolerance)
    rows[[length(rows) + 1L]] <- .check_row(
      check = paste("coefficient:", term),
      expected = expected,
      actual = actual,
      tolerance = tolerance,
      passed = ok
    )
  }

  checks <- do.call(rbind, rows)
  rownames(checks) <- NULL
  list(checks = checks, passed = all(checks$passed))
}

validate_reference_calculations <- function(data, reference_values, tolerance = 1e-6) {
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  if (!is.list(reference_values) || length(reference_values) == 0) {
    stop("`reference_values` must be a non-empty list")
  }
  tolerance <- suppressWarnings(as.numeric(tolerance))
  if (length(tolerance) != 1 || !is.finite(tolerance) || tolerance <= 0) {
    stop("`tolerance` must be a positive number")
  }

  rows <- list()

  if (!is.null(reference_values$means)) {
    for (col in names(reference_values$means)) {
      expected <- as.numeric(reference_values$means[[col]])
      actual <- if (col %in% names(data)) mean(data[[col]], na.rm = TRUE) else NA_real_
      rows[[length(rows) + 1L]] <- .check_row(
        check = paste("reference mean:", col),
        expected = expected,
        actual = actual,
        tolerance = tolerance,
        passed = .is_within_tolerance(actual, expected, tolerance)
      )
    }
  }

  if (!is.null(reference_values$sds)) {
    for (col in names(reference_values$sds)) {
      expected <- as.numeric(reference_values$sds[[col]])
      actual <- if (col %in% names(data)) stats::sd(data[[col]], na.rm = TRUE) else NA_real_
      rows[[length(rows) + 1L]] <- .check_row(
        check = paste("reference sd:", col),
        expected = expected,
        actual = actual,
        tolerance = tolerance,
        passed = .is_within_tolerance(actual, expected, tolerance)
      )
    }
  }

  if (!is.null(reference_values$correlations)) {
    for (pair in names(reference_values$correlations)) {
      cols <- strsplit(pair, ":", fixed = TRUE)[[1]]
      expected <- as.numeric(reference_values$correlations[[pair]])
      actual <- if (length(cols) == 2L && all(cols %in% names(data))) {
        stats::cor(data[[cols[1]]], data[[cols[2]]], use = "complete.obs")
      } else {
        NA_real_
      }
      rows[[length(rows) + 1L]] <- .check_row(
        check = paste("reference correlation:", pair),
        expected = expected,
        actual = actual,
        tolerance = tolerance,
        passed = .is_within_tolerance(actual, expected, tolerance)
      )
    }
  }

  if (!is.null(reference_values$group_means) && "Traffic_Level" %in% names(data) &&
      "Response_Time" %in% names(data)) {
    for (grp in names(reference_values$group_means)) {
      expected <- as.numeric(reference_values$group_means[[grp]])
      subset_vals <- data$Response_Time[data$Traffic_Level == grp]
      actual <- if (length(subset_vals) > 0) mean(subset_vals, na.rm = TRUE) else NA_real_
      rows[[length(rows) + 1L]] <- .check_row(
        check = paste("reference group mean:", grp),
        expected = expected,
        actual = actual,
        tolerance = tolerance,
        passed = .is_within_tolerance(actual, expected, tolerance)
      )
    }
  }

  if (length(rows) == 0L) stop("`reference_values` contained no supported check groups")
  checks <- do.call(rbind, rows)
  rownames(checks) <- NULL
  list(checks = checks, passed = all(checks$passed))
}

validate_simulator_ground_truth <- function(data, normalization_scales,
                                            model_spec = NULL, tolerance = 0.10) {
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  required_cols <- c("Packet_Rate", "Bandwidth", "Active_Connections",
                     "CPU_Usage", "Response_Time")
  missing_cols <- setdiff(required_cols, names(data))
  if (length(missing_cols)) {
    stop("missing required columns: ", paste(missing_cols, collapse = ", "))
  }

  if (is.null(model_spec)) {
    model_spec <- list(
      cpu_intercept = 12,
      cpu_load_coef = 75,
      cpu_noise_sd = 3,
      rt_intercept = 25,
      rt_load_coef = 100,
      rt_cpu_coef = 450,
      sat_threshold = 0.7,
      sat_coef = 3500,
      sat_power = 3,
      rt_noise_sd = 25
    )
  }

  s_pkt <- as.numeric(normalization_scales[["Packet_Rate"]])
  s_bw  <- as.numeric(normalization_scales[["Bandwidth"]])
  s_con <- as.numeric(normalization_scales[["Active_Connections"]])
  if (!all(is.finite(c(s_pkt, s_bw, s_con))) || any(c(s_pkt, s_bw, s_con) <= 0)) {
    stop("`normalization_scales` must supply positive finite scales for Packet_Rate, Bandwidth, Active_Connections")
  }

  load_index <- (
    pmin(data$Packet_Rate / s_pkt, 1.0) +
    pmin(data$Bandwidth / s_bw, 1.0) +
    pmin(data$Active_Connections / s_con, 1.0)
  ) / 3.0
  above <- pmax(0.0, (load_index - model_spec$sat_threshold) / (1.0 - model_spec$sat_threshold))
  saturation <- above ^ model_spec$sat_power

  gt_frame <- data.frame(
    Load_Index = load_index,
    CPU_Frac = data$CPU_Usage / 100.0,
    Saturation = saturation,
    CPU_Usage = data$CPU_Usage,
    Response_Time = data$Response_Time
  )

  cpu_model <- stats::lm(CPU_Usage ~ Load_Index, data = gt_frame)
  cpu_truth <- list(
    "(Intercept)" = model_spec$cpu_intercept,
    Load_Index = model_spec$cpu_load_coef
  )
  cpu_val <- validate_model(cpu_model, gt_frame, cpu_truth, tolerance = tolerance)

  rt_model <- stats::lm(Response_Time ~ Load_Index + CPU_Frac + Saturation, data = gt_frame)
  rt_truth <- list(
    "(Intercept)" = model_spec$rt_intercept,
    Load_Index = model_spec$rt_load_coef,
    CPU_Frac = model_spec$rt_cpu_coef,
    Saturation = model_spec$sat_coef
  )
  rt_val <- validate_model(rt_model, gt_frame, rt_truth, tolerance = tolerance)

  sigma_checks <- rbind(
    .check_row(
      check = "residual sd: CPU_Usage equation",
      expected = model_spec$cpu_noise_sd,
      actual = summary(cpu_model)$sigma,
      tolerance = tolerance,
      passed = .is_within_tolerance(summary(cpu_model)$sigma, model_spec$cpu_noise_sd, tolerance)
    ),
    .check_row(
      check = "residual sd: Response_Time equation",
      expected = model_spec$rt_noise_sd,
      actual = summary(rt_model)$sigma,
      tolerance = tolerance,
      passed = .is_within_tolerance(summary(rt_model)$sigma, model_spec$rt_noise_sd, tolerance)
    )
  )

  cpu_checks <- cpu_val$checks
  cpu_checks$check <- paste0("[CPU] ", cpu_checks$check)
  rt_checks <- rt_val$checks
  rt_checks$check <- paste0("[Response_Time] ", rt_checks$check)

  all_checks <- rbind(cpu_checks, rt_checks, sigma_checks)
  rownames(all_checks) <- NULL

  # Diagnostic summary for M1/M2/M3 feedback (collinearity & saturation coverage)
  raw_lm <- stats::lm(
    Response_Time ~ Packet_Rate + Bandwidth + Active_Connections + CPU_Usage,
    data = data
  )
  X <- stats::model.matrix(raw_lm)[, -1, drop = FALSE]
  vifs <- vapply(seq_len(ncol(X)), function(j) {
    1 / (1 - summary(stats::lm(X[, j] ~ X[, -j, drop = FALSE]))$r.squared)
  }, numeric(1))
  names(vifs) <- colnames(X)

  list(
    checks = all_checks,
    passed = all(all_checks$passed),
    cpu_r_squared = summary(cpu_model)$r.squared,
    rt_r_squared = summary(rt_model)$r.squared,
    raw_model_r_squared = summary(raw_lm)$r.squared,
    raw_model_vifs = vifs,
    fraction_above_saturation = mean(load_index > model_spec$sat_threshold)
  )
}

run_validation_suite <- function(
    master_csv = "data/processed/MasterDataset.CSV",
    tolerance = 0.10,
    normalization_scales = c(
      Packet_Rate = 600.0,
      Bandwidth = 3.980780406132651,
      Active_Connections = 14.0
    )) {
  results <- list()

  # 1. Controlled synthetic linear ground-truth recovery
  set.seed(2026)
  n <- 2000L
  syn_lin <- data.frame(
    Packet_Rate = stats::runif(n, 0, 1000),
    Bandwidth = stats::runif(n, 0, 100),
    Active_Connections = stats::runif(n, 1, 500),
    CPU_Usage = stats::runif(n, 10, 90)
  )
  lin_truth <- list(
    "(Intercept)" = 25.0,
    Packet_Rate = 0.20,
    Bandwidth = 1.50,
    Active_Connections = 0.10,
    CPU_Usage = 4.50
  )
  syn_lin$Response_Time <- (
    lin_truth[["(Intercept)"]]
    + lin_truth$Packet_Rate * syn_lin$Packet_Rate
    + lin_truth$Bandwidth * syn_lin$Bandwidth
    + lin_truth$Active_Connections * syn_lin$Active_Connections
    + lin_truth$CPU_Usage * syn_lin$CPU_Usage
    + stats::rnorm(n, mean = 0, sd = 10)
  )
  lin_model <- stats::lm(
    Response_Time ~ Packet_Rate + Bandwidth + Active_Connections + CPU_Usage,
    data = syn_lin
  )
  results$synthetic_linear <- validate_model(lin_model, syn_lin, lin_truth, tolerance = 0.05)

  # 2. Controlled synthetic centered polynomial ground-truth recovery
  set.seed(2027)
  pr <- stats::runif(n, 0, 1000)
  center <- mean(pr)
  bw <- stats::runif(n, 0, 100)
  syn_poly <- data.frame(Packet_Rate = pr, Bandwidth = bw)
  syn_poly$Response_Time <- (
    200.0
    + 0.35 * (pr - center)
    + 0.0008 * (pr - center)^2
    + 2.0 * bw
    + stats::rnorm(n, mean = 0, sd = 8)
  )
  c_str <- format(center, digits = 17, scientific = FALSE)
  poly_form <- stats::as.formula(sprintf(
    "Response_Time ~ I(Packet_Rate - (%s)) + I((Packet_Rate - (%s))^2) + Bandwidth",
    c_str, c_str
  ))
  poly_model <- stats::lm(poly_form, data = syn_poly)
  poly_term_names <- attr(stats::terms(poly_model), "term.labels")
  poly_truth <- stats::setNames(
    list(200.0, 0.35, 0.0008, 2.0),
    c("(Intercept)", poly_term_names)
  )
  results$synthetic_polynomial <- validate_model(poly_model, syn_poly, poly_truth, tolerance = 0.05)

  # 3. Deterministic reference-dataset verification (exact known summary values)
  ref_df <- data.frame(
    Packet_Rate = c(100, 200, 300, 400, 500, 600),
    Bandwidth = c(10, 20, 30, 40, 50, 60),
    Active_Connections = c(2, 4, 6, 8, 10, 12),
    CPU_Usage = c(20, 30, 40, 50, 60, 70),
    Response_Time = c(100, 150, 200, 300, 400, 500),
    Traffic_Level = c("Normal", "Normal", "Elevated", "Elevated", "DDoS-like", "DDoS-like"),
    stringsAsFactors = FALSE
  )
  ref_expected <- list(
    means = list(Packet_Rate = 350, Bandwidth = 35, Response_Time = 275),
    sds = list(Packet_Rate = stats::sd(c(100, 200, 300, 400, 500, 600))),
    correlations = list("Packet_Rate:Bandwidth" = 1.0),
    group_means = list(Normal = 125, Elevated = 250, "DDoS-like" = 450)
  )
  results$reference_calculations <- validate_reference_calculations(ref_df, ref_expected, tolerance = 1e-9)

  # 4. MasterDataset.CSV simulator ground-truth validation (when present)
  if (file.exists(master_csv)) {
    master <- utils::read.csv(master_csv, stringsAsFactors = FALSE)
    results$master_ground_truth <- validate_simulator_ground_truth(
      master,
      normalization_scales = normalization_scales,
      tolerance = tolerance
    )
  }

  overall_passed <- all(vapply(results, function(r) isTRUE(r$passed), logical(1)))
  list(results = results, passed = overall_passed)
}

# Run standalone validation report only when invoked directly via `Rscript r_engine/validation_tests.R`
.cli_file <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE))
if (length(.cli_file) == 1L && identical(basename(.cli_file), "validation_tests.R")) {
  suite <- run_validation_suite()
  for (section in names(suite$results)) {
    cat(sprintf("\n=== %s (passed = %s) ===\n", section, suite$results[[section]]$passed))
    print(suite$results[[section]]$checks)
  }
  if (!is.null(suite$results$master_ground_truth)) {
    mgt <- suite$results$master_ground_truth
    cat(sprintf(
      "\nMaster diagnostics: CPU R^2 = %.4f, RT ground-truth R^2 = %.4f, Raw 4-predictor R^2 = %.4f, Saturation fraction = %.2f%%\n",
      mgt$cpu_r_squared, mgt$rt_r_squared, mgt$raw_model_r_squared, 100 * mgt$fraction_above_saturation
    ))
    cat("Raw 4-predictor VIFs:\n")
    print(round(mgt$raw_model_vifs, 3))
  }
  cat(sprintf("\nOVERALL VALIDATION SUITE PASSED: %s\n", suite$passed))
  quit(status = if (isTRUE(suite$passed)) 0L else 1L, save = "no")
}
