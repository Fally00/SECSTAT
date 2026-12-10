# validation_tests.R - validate_model(model, reference_data, truth, tolerance)
# truth: named list of the TRUE coefficients of the simulator, named like the
# model's coefficients (e.g. list(`(Intercept)` = 10, Packet_Rate = 0.05)).
# tolerance: relative error allowed (0.1 = 10%); absolute error if the truth is 0.
# Returns list(checks = data.frame(check, expected, actual, tolerance, passed), passed = logical).

validate_model <- function(model, reference_data, truth, tolerance) {
  if (!inherits(model, "lm")) stop("`model` must be a fitted lm model")
  if (!is.data.frame(reference_data)) stop("`reference_data` must be a data frame")
  if (!is.list(truth) || length(truth) == 0 || is.null(names(truth))) {
    stop("`truth` must be a named list of true coefficient values")
  }
  tolerance <- suppressWarnings(as.numeric(tolerance))
  if (length(tolerance) != 1 || !is.finite(tolerance) || tolerance <= 0) stop("`tolerance` must be a positive number")

  form <- stats::formula(model)
  needed <- all.vars(form)
  has_vars <- all(needed %in% names(reference_data))
  rows <- list(data.frame(check = "reference data has every model variable",
                          expected = NA_real_, actual = NA_real_, tolerance = NA_real_,
                          passed = has_vars, stringsAsFactors = FALSE))

  est <- stats::coef(model)
  for (term in names(truth)) {
    expected <- suppressWarnings(as.numeric(truth[[term]]))
    actual <- if (term %in% names(est)) unname(est[[term]]) else NA_real_
    allowed <- if (is.finite(expected) && expected != 0) tolerance * abs(expected) else tolerance
    ok <- is.finite(actual) && is.finite(expected) && abs(actual - expected) <= allowed
    rows[[length(rows) + 1]] <- data.frame(check = paste("coefficient:", term),
                                           expected = expected, actual = actual,
                                           tolerance = tolerance, passed = ok,
                                           stringsAsFactors = FALSE)
  }
  checks <- do.call(rbind, rows)
  list(checks = checks, passed = all(checks$passed))
}
