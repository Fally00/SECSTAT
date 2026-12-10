# correlation.R - correlation_analysis(data, columns = NULL)
# Returns list(correlations = data.frame, p_values = data.frame).

check_columns <- function(data, cols) {
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  missing_cols <- setdiff(cols, names(data))
  if (length(missing_cols)) stop("columns not found: ", paste(missing_cols, collapse = ", "))
  not_numeric <- cols[!vapply(data[cols], is.numeric, logical(1))]
  if (length(not_numeric)) stop("columns must be numeric: ", paste(not_numeric, collapse = ", "))
  invisible(TRUE)
}

correlation_analysis <- function(data, columns = NULL) {
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  if (is.null(columns)) columns <- names(data)[vapply(data, is.numeric, logical(1))]
  columns <- as.character(columns)
  if (length(columns) < 2) stop("need at least two numeric columns")
  check_columns(data, columns)
  d <- data[columns]
  d <- d[stats::complete.cases(d), , drop = FALSE]
  if (nrow(d) < 3) stop("need at least 3 complete rows")

  r <- suppressWarnings(stats::cor(d))
  p <- matrix(NA_real_, ncol(d), ncol(d), dimnames = list(columns, columns))
  for (i in seq_along(columns)) {
    for (j in seq_along(columns)) {
      if (i != j) {
        p[i, j] <- tryCatch(suppressWarnings(stats::cor.test(d[[i]], d[[j]])$p.value),
                            error = function(e) NA_real_)
      }
    }
  }
  as_table <- function(m) {
    data.frame(variable = rownames(m), as.data.frame(m),
               row.names = NULL, check.names = FALSE, stringsAsFactors = FALSE)
  }
  list(correlations = as_table(r), p_values = as_table(p))
}
