# simple_regression.R - fit_simple_regression(data, response, predictor)
# Returns list(model, coefficients, fit). The model is saved as .rds by the runner.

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

fit_simple_regression <- function(data, response, predictor) {
  check_columns(data, c(response, predictor))
  if (identical(response, predictor)) stop("response and predictor must be different columns")
  data <- data[stats::complete.cases(data[c(response, predictor)]), , drop = FALSE]
  if (nrow(data) < 3) stop("need at least 3 complete observations")
  if (length(unique(data[[predictor]])) < 2) stop("the predictor does not vary")
  model <- stats::lm(stats::reformulate(predictor, response, env = globalenv()), data = data)
  list(model = model, coefficients = coef_table(model), fit = fit_table(model))
}
