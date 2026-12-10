# descriptive.R - descriptive_statistics(data, columns = names(data))
# Only defines functions: no input prompts, no plots (called by r_runner.py).

check_columns <- function(data, cols) {
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  missing_cols <- setdiff(cols, names(data))
  if (length(missing_cols)) stop("columns not found: ", paste(missing_cols, collapse = ", "))
  not_numeric <- cols[!vapply(data[cols], is.numeric, logical(1))]
  if (length(not_numeric)) stop("columns must be numeric: ", paste(not_numeric, collapse = ", "))
  invisible(TRUE)
}

descriptive_statistics <- function(data, columns = names(data)) {
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  # No columns given: use every numeric column (skips Traffic_Level)
  if (missing(columns)) columns <- names(data)[vapply(data, is.numeric, logical(1))]
  columns <- as.character(columns)
  if (length(columns) == 0) stop("no columns selected")
  check_columns(data, columns)
  rows <- lapply(columns, function(col) {
    x <- data[[col]]
    x <- x[is.finite(x)]
    if (length(x) == 0) stop("column has no finite values: ", col)
    q <- unname(stats::quantile(x, c(0.25, 0.5, 0.75), type = 7))
    data.frame(variable = col, n = length(x), mean = mean(x),
               sd = if (length(x) > 1) stats::sd(x) else NA_real_,
               min = min(x), q1 = q[1], median = q[2], q3 = q[3], max = max(x),
               stringsAsFactors = FALSE)
  })
  do.call(rbind, rows)
}
