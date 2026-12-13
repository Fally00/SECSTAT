# validation_tests.R - validate_model(model, reference_data, truth, tolerance)
# Owned by M9 [Omar Tarek].
#
# Only defines functions: no input prompts, no plots, no top-level execution
# (sourced directly by backend/r_engine/r_runner.py).
#
# validate_model(model, reference_data = NULL, truth, tolerance, data = NULL)
# - model: fitted lm model.
# - reference_data (or data, as passed by r_runner.py): data frame used to
#   verify variable compatibility and finite out-of-sample/reference predictions.
# - truth: named list (or named numeric vector) of the TRUE coefficients of the
#   simulator, named like the model's coefficients
#   (e.g. list(`(Intercept)` = 25, Packet_Rate = 0.0556, CPU_Usage = 4.5)).
# - tolerance: relative error allowed (0.1 = 10%); absolute error if truth is 0.
# Returns list(checks = data.frame(check, expected, actual, tolerance, passed),
#              passed = logical).

.make_check_row <- function(check, expected, actual, tolerance, passed) {
  data.frame(
    check = as.character(check),
    expected = as.numeric(expected),
    actual = as.numeric(actual),
    tolerance = as.numeric(tolerance),
    passed = isTRUE(passed),
    stringsAsFactors = FALSE
  )
}

validate_model <- function(model, reference_data = NULL, truth, tolerance, data = NULL) {
  if (!inherits(model, "lm")) stop("`model` must be a fitted lm model")
  if (is.null(reference_data) && !is.null(data)) {
    reference_data <- data
  }
  if (!is.data.frame(reference_data)) stop("`reference_data` must be a data frame")
  if (nrow(reference_data) < 1) stop("`reference_data` must contain at least one row")

  if (is.numeric(truth) && !is.null(names(truth))) {
    truth <- as.list(truth)
  }
  if (!is.list(truth) || length(truth) == 0 || is.null(names(truth)) || any(names(truth) == "")) {
    stop("`truth` must be a named list of true coefficient values")
  }
  tolerance <- suppressWarnings(as.numeric(tolerance))
  if (length(tolerance) != 1 || !is.finite(tolerance) || tolerance <= 0) {
    stop("`tolerance` must be a positive number")
  }

  form <- stats::formula(model)
  needed <- all.vars(form)
  has_vars <- all(needed %in% names(reference_data))

  rows <- list(
    .make_check_row(
      check = "reference data has every model variable",
      expected = length(needed),
      actual = sum(needed %in% names(reference_data)),
      tolerance = 0,
      passed = has_vars
    )
  )

  if (has_vars) {
    ref_subset <- reference_data[, needed, drop = FALSE]
    complete_mask <- stats::complete.cases(ref_subset)
    n_complete <- sum(complete_mask)
    has_complete <- n_complete >= 1
    rows[[length(rows) + 1]] <- .make_check_row(
      check = "reference data has complete observations",
      expected = 1,
      actual = n_complete,
      tolerance = 0,
      passed = has_complete
    )

    if (has_complete) {
      complete_ref <- ref_subset[complete_mask, , drop = FALSE]
      preds <- tryCatch(
        suppressWarnings(as.numeric(stats::predict(model, newdata = complete_ref))),
        error = function(e) rep(NA_real_, n_complete)
      )
      n_finite <- sum(is.finite(preds))
      rows[[length(rows) + 1]] <- .make_check_row(
        check = "reference predictions are finite",
        expected = n_complete,
        actual = n_finite,
        tolerance = 0,
        passed = (length(preds) == n_complete) && all(is.finite(preds))
      )
    }
  } else {
    rows[[length(rows) + 1]] <- .make_check_row(
      check = "reference data has complete observations",
      expected = 1,
      actual = 0,
      tolerance = 0,
      passed = FALSE
    )
    rows[[length(rows) + 1]] <- .make_check_row(
      check = "reference predictions are finite",
      expected = 1,
      actual = 0,
      tolerance = 0,
      passed = FALSE
    )
  }

  est <- stats::coef(model)
  for (term in names(truth)) {
    expected <- suppressWarnings(as.numeric(truth[[term]]))
    if (length(expected) != 1) expected <- NA_real_
    actual <- if (term %in% names(est)) unname(est[[term]]) else NA_real_
    allowed <- if (is.finite(expected) && expected != 0) tolerance * abs(expected) else tolerance
    ok <- is.finite(actual) && is.finite(expected) && abs(actual - expected) <= allowed
    rows[[length(rows) + 1]] <- .make_check_row(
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

compare_reference_predictions <- function(model, reference_data, response = NULL) {
  if (!inherits(model, "lm")) stop("`model` must be a fitted lm model")
  if (!is.data.frame(reference_data)) stop("`reference_data` must be a data frame")
  form <- stats::formula(model)
  if (is.null(response)) {
    response <- all.vars(form[[2]])[1]
  }
  needed <- unique(c(response, all.vars(form)))
  absent <- setdiff(needed, names(reference_data))
  if (length(absent)) stop("reference_data is missing: ", paste(absent, collapse = ", "))

  d <- reference_data[stats::complete.cases(reference_data[, needed, drop = FALSE]), needed, drop = FALSE]
  if (nrow(d) < 1) stop("reference_data has no complete observations")

  observed <- as.numeric(d[[response]])
  predicted <- as.numeric(stats::predict(model, newdata = d))
  errors <- observed - predicted
  ss_res <- sum(errors^2)
  ss_tot <- sum((observed - mean(observed))^2)
  r_squared <- if (ss_tot > 0) 1 - ss_res / ss_tot else NA_real_

  data.frame(
    n = nrow(d),
    rmse = sqrt(mean(errors^2)),
    mae = mean(abs(errors)),
    r_squared = r_squared,
    mean_observed = mean(observed),
    mean_predicted = mean(predicted),
    mean_bias = mean(predicted - observed),
    row.names = NULL,
    stringsAsFactors = FALSE
  )
}

validate_simulator_recovery <- function(
  reference_data,
  normalization_scales = list(
    Packet_Rate = 600.0,
    Bandwidth = 3.980780406132651,
    Active_Connections = 14.0
  ),
  tolerance = 0.10
) {
  if (!is.data.frame(reference_data)) stop("`reference_data` must be a data frame")
  required <- c("Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage", "Response_Time")
  absent <- setdiff(required, names(reference_data))
  if (length(absent)) stop("reference_data is missing: ", paste(absent, collapse = ", "))

  d <- reference_data[stats::complete.cases(reference_data[, required, drop = FALSE]), required, drop = FALSE]
  s_pr <- as.numeric(normalization_scales[["Packet_Rate"]])
  s_bw <- as.numeric(normalization_scales[["Bandwidth"]])
  s_ac <- as.numeric(normalization_scales[["Active_Connections"]])
  if (!all(is.finite(c(s_pr, s_bw, s_ac))) || any(c(s_pr, s_bw, s_ac) <= 0)) {
    stop("`normalization_scales` must contain positive finite values")
  }

  d$Load_Index <- (
    pmin(d$Packet_Rate / s_pr, 1.0) +
    pmin(d$Bandwidth / s_bw, 1.0) +
    pmin(d$Active_Connections / s_ac, 1.0)
  ) / 3.0
  d$CPU_Frac <- d$CPU_Usage / 100.0
  d$Saturation <- pmax(0.0, (d$Load_Index - 0.7) / 0.3)^3

  cpu_model <- stats::lm(CPU_Usage ~ Load_Index, data = d)
  cpu_truth <- list(`(Intercept)` = 12.0, Load_Index = 75.0)
  cpu_validation <- validate_model(cpu_model, d, cpu_truth, tolerance)

  rt_model <- stats::lm(Response_Time ~ Load_Index + CPU_Frac + Saturation, data = d)
  rt_truth <- list(
    `(Intercept)` = 25.0,
    Load_Index = 100.0,
    CPU_Frac = 450.0,
    Saturation = 3500.0
  )
  rt_validation <- validate_model(rt_model, d, rt_truth, tolerance)

  list(
    cpu = cpu_validation,
    response_time = rt_validation,
    cpu_metrics = compare_reference_predictions(cpu_model, d, "CPU_Usage"),
    response_time_metrics = compare_reference_predictions(rt_model, d, "Response_Time"),
    passed = isTRUE(cpu_validation$passed) && isTRUE(rt_validation$passed)
  )
}
