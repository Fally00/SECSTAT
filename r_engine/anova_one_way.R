# anova_one_way.R - one_way_anova(data, response, group)
# Returns list(model, anova, group_summary). The aov model is saved by the runner
# so that posthoc.R (Tukey) can use it.

one_way_anova <- function(data, response, group) {
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  absent <- setdiff(c(response, group), names(data))
  if (length(absent)) stop("columns not found: ", paste(absent, collapse = ", "))
  if (!is.numeric(data[[response]])) stop("the response must be numeric")
  data <- data[stats::complete.cases(data[c(response, group)]), c(response, group), drop = FALSE]
  data[[group]] <- factor(data[[group]])
  counts <- table(data[[group]])
  if (length(counts) < 2) stop("the group column needs at least 2 groups")
  if (any(counts < 2)) stop("every group needs at least 2 observations")

  model <- stats::aov(stats::reformulate(group, response, env = globalenv()), data = data)
  tab <- summary(model)[[1]]
  anova_df <- data.frame(term = trimws(rownames(tab)), df = tab[["Df"]],
                         sum_sq = tab[["Sum Sq"]], mean_sq = tab[["Mean Sq"]],
                         f_value = tab[["F value"]], p_value = tab[["Pr(>F)"]],
                         row.names = NULL, stringsAsFactors = FALSE)
  group_summary <- do.call(rbind, lapply(levels(data[[group]]), function(g) {
    x <- data[[response]][data[[group]] == g]
    data.frame(group = g, n = length(x), mean = mean(x), sd = stats::sd(x),
               stringsAsFactors = FALSE)
  }))
  list(model = model, anova = anova_df, group_summary = group_summary)
}
