# polynomial_regression.R
# fit_polynomial_regression(data, response, predictor, degree = 2, additional_predictors = NULL)
# Returns list(model, coefficients, fit, terms).
#
# The focal predictor is CENTERED at its mean inside the formula, e.g.
#   Response_Time ~ I(Packet_Rate - (c)) + I((Packet_Rate - (c))^2) + Bandwidth + ...
# so predict() works on raw (uncentered) new data.

check_columns <- function(data, cols) {
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  missing_cols <- setdiff(cols, names(data))
  if (length(missing_cols)) stop("columns not found: ", paste(missing_cols, collapse = ", "))
  not_numeric <- cols[!vapply(data[cols], is.numeric, logical(1))]
  if (length(not_numeric)) stop("columns must be numeric: ", paste(not_numeric, collapse = ", "))
  invisible(TRUE)
}

coef_table <- function(model) {
  s <- summary(model)$coefficients
  data.frame(term = rownames(s), estimate = s[, 1], std_error = s[, 2],
             t_value = s[, 3], p_value = s[, 4],
             row.names = NULL, stringsAsFactors = FALSE)
}

fit_table <- function(model) {
  s <- summary(model)
  f <- s$fstatistic
  data.frame(n = stats::nobs(model), r_squared = s$r.squared,
             adj_r_squared = s$adj.r.squared, sigma = s$sigma,
             f_statistic = unname(f["value"]), df_model = unname(f["numdf"]),
             df_residual = unname(f["dendf"]),
             p_value = unname(stats::pf(f["value"], f["numdf"], f["dendf"], lower.tail = FALSE)),
             row.names = NULL)
}

fit_polynomial_regression <- function(data, response, predictor, degree = 2,
                                      additional_predictors = NULL) {
  degree <- suppressWarnings(as.integer(degree))
  if (is.na(degree) || degree < 2) stop("degree must be an integer >= 2")
  additional_predictors <- as.character(additional_predictors)
  cols <- c(response, predictor, additional_predictors)
  if (anyDuplicated(cols)) stop("response, predictor and additional_predictors must be different columns")
  check_columns(data, cols)
  data <- data[stats::complete.cases(data[cols]), , drop = FALSE]
  if (length(unique(data[[predictor]])) <= degree) {
    stop("the predictor needs more distinct values than the polynomial degree")
  }
  if (nrow(data) <= degree + length(additional_predictors) + 1) stop("not enough observations")

  center <- format(mean(data[[predictor]]), digits = 17, scientific = FALSE)
  poly_terms <- vapply(seq_len(degree), function(k) {
    if (k == 1) sprintf("I(%s - (%s))", predictor, center)
    else sprintf("I((%s - (%s))^%d)", predictor, center, k)
  }, character(1))
  rhs <- c(poly_terms, additional_predictors)
  form <- stats::as.formula(paste(response, "~", paste(rhs, collapse = " + ")), env = globalenv())

  model <- stats::lm(form, data = data)
  labels <- attr(stats::terms(model), "term.labels")
  terms_df <- data.frame(term = labels,
                         degree = c(seq_len(degree), rep(1L, length(additional_predictors))),
                         stringsAsFactors = FALSE)
  list(model = model, coefficients = coef_table(model), fit = fit_table(model), terms = terms_df)
}
