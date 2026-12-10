# multiple_regression.R - fit_multiple_regression(data, response, predictors)
# Returns list(model, coefficients, fit).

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

fit_multiple_regression <- function(data, response, predictors) {
  predictors <- as.character(predictors)
  if (length(predictors) < 1) stop("at least one predictor is required")
  if (response %in% predictors) stop("the response cannot also be a predictor")
  if (anyDuplicated(predictors)) stop("predictors must be unique")
  check_columns(data, c(response, predictors))
  data <- data[stats::complete.cases(data[c(response, predictors)]), , drop = FALSE]
  if (nrow(data) <= length(predictors) + 1) stop("not enough observations for this many predictors")
  constant <- predictors[!vapply(data[predictors], function(x) length(unique(x)) > 1, logical(1))]
  if (length(constant)) stop("predictors that do not vary: ", paste(constant, collapse = ", "))
  model <- stats::lm(stats::reformulate(predictors, response, env = globalenv()), data = data)
  list(model = model, coefficients = coef_table(model), fit = fit_table(model))
}
