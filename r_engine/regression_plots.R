
library(shiny)
library(ggplot2)

# ---- Helpers ----------------------------------------------------------------

# Turn pasted text ("x y" or "x,y" per line) into a clean data frame.
# A non-numeric header line is dropped automatically.
parse_xy <- function(txt) {
  txt   <- gsub("[,;\t]+", " ", txt)
  lines <- trimws(strsplit(txt, "\n")[[1]])
  lines <- lines[nzchar(lines)]
  rows  <- strsplit(lines, "\\s+")
  rows  <- rows[lengths(rows) >= 2]
  d <- data.frame(
    x = suppressWarnings(as.numeric(vapply(rows, `[`, "", 1))),
    y = suppressWarnings(as.numeric(vapply(rows, `[`, "", 2)))
  )
  d[complete.cases(d), , drop = FALSE]
}

# Fitted values + confidence (+ prediction for lm) bands on a grid
fit_curve <- function(model, newdata, level = 0.95) {
  alpha <- 1 - level
  if (inherits(model, "glm")) {
    p <- predict(model, newdata, type = "link", se.fit = TRUE)
    z <- qnorm(1 - alpha / 2)
    li <- family(model)$linkinv
    out <- cbind(newdata, fit = li(p$fit),
                 ci_lwr = li(p$fit - z * p$se.fit),
                 ci_upr = li(p$fit + z * p$se.fit))
  } else if (inherits(model, "lm")) {
    ci <- predict(model, newdata, interval = "confidence", level = level)
    pi <- predict(model, newdata, interval = "prediction", level = level)
    out <- cbind(newdata, fit = ci[, "fit"],
                 ci_lwr = ci[, "lwr"], ci_upr = ci[, "upr"],
                 pi_lwr = pi[, "lwr"], pi_upr = pi[, "upr"])
  } else {  # loess
    p  <- predict(model, newdata, se = TRUE)
    tq <- qt(1 - alpha / 2, p$df)
    out <- cbind(newdata, fit = p$fit,
                 ci_lwr = p$fit - tq * p$se.fit,
                 ci_upr = p$fit + tq * p$se.fit)
  }
  rownames(out) <- NULL
  out
}

diagnostics_data <- function(model) {
  out <- data.frame(obs = seq_along(fitted(model)),
                    fitted = as.numeric(fitted(model)),
                    resid  = as.numeric(resid(model)))
  if (inherits(model, "lm") || inherits(model, "glm")) {
    sr <- rstandard(model)
    qq <- qqnorm(sr, plot.it = FALSE)
    out$std_resid      <- as.numeric(sr)
    out$sqrt_abs_resid <- sqrt(abs(out$std_resid))
    out$leverage       <- as.numeric(hatvalues(model))
    out$cooks_d        <- as.numeric(cooks.distance(model))
    out$qq_theoretical <- qq$x
    out$qq_sample      <- qq$y
  }
  out
}

sample_text <- paste(
  "x y", "1 2.1", "2 3.9", "3 6.2", "4 7.8", "5 10.1",
  "6 12.3", "7 13.8", "8 16.4", "9 18.1", "10 19.7",
  sep = "\n"
)

# ---- UI ---------------------------------------------------------------------

ui <- fluidPage(
  titlePanel("Regression plot-data builder"),
  sidebarLayout(
    sidebarPanel(
      radioButtons("mode", "How do you want to enter data?",
                   c("Type / paste" = "paste", "Upload CSV" = "upload")),
      conditionalPanel(
        "input.mode == 'paste'",
        textAreaInput("txt", "One 'x y' pair per line (spaces, commas or tabs)",
                      value = sample_text, rows = 10),
        actionButton("clear", "Clear")
      ),
      conditionalPanel(
        "input.mode == 'upload'",
        fileInput("file", "CSV file (first two columns = x, y)", accept = ".csv")
      ),
      hr(),
      selectInput("type", "Model",
                  c("Linear" = "linear", "Polynomial" = "poly",
                    "Logarithmic: y ~ log(x)" = "log",
                    "Exponential: log(y) ~ x" = "exp",
                    "LOESS (smooth)" = "loess",
                    "Logistic (y must be 0/1)" = "logistic")),
      conditionalPanel("input.type == 'poly'",
                       sliderInput("deg", "Polynomial degree", 2, 6, 2, step = 1)),
      conditionalPanel("input.type == 'loess'",
                       sliderInput("span", "LOESS span", 0.3, 1.5, 0.8, step = 0.05)),
      sliderInput("level", "Confidence level", 0.80, 0.99, 0.95, step = 0.01),
      checkboxInput("show_ci", "Show confidence band", TRUE),
      checkboxInput("show_pi", "Show prediction band (lm models)", FALSE),
      hr(),
      downloadButton("dl_curve", "Download curve data"),
      downloadButton("dl_diag", "Download diagnostics")
    ),
    mainPanel(
      tabsetPanel(
        tabPanel("Fit", plotOutput("fit_plot", height = 450), br(),
                 h4("Plot-ready curve data (first 15 rows)"),
                 tableOutput("curve_tbl")),
        tabPanel("Diagnostics",
                 plotOutput("resid_plot", height = 350),
                 plotOutput("qq_plot", height = 350)),
        tabPanel("Model summary", verbatimTextOutput("summ")),
        tabPanel("Your data", tableOutput("data_tbl"))
      )
    )
  )
)

# ---- Server -----------------------------------------------------------------

server <- function(input, output, session) {

  observeEvent(input$clear, updateTextAreaInput(session, "txt", value = ""))

  dat <- reactive({
    if (input$mode == "upload") {
      req(input$file)
      raw <- read.csv(input$file$datapath)
      validate(need(ncol(raw) >= 2, "The CSV needs at least two columns."))
      d <- data.frame(x = suppressWarnings(as.numeric(raw[[1]])),
                      y = suppressWarnings(as.numeric(raw[[2]])))
      d[complete.cases(d), , drop = FALSE]
    } else {
      parse_xy(input$txt)
    }
  })

  fit <- reactive({
    d <- dat()
    validate(need(nrow(d) >= 3, "Enter at least 3 numeric (x, y) pairs."),
             need(length(unique(d$x)) >= 3, "Need at least 3 distinct x values."))

    m <- switch(input$type,
      linear = lm(y ~ x, d),
      poly   = {
        validate(need(length(unique(d$x)) > input$deg,
                      "Need more distinct x values than the polynomial degree."))
        lm(y ~ poly(x, input$deg), d)
      },
      log    = {
        validate(need(all(d$x > 0), "Logarithmic model needs all x > 0."))
        lm(y ~ log(x), d)
      },
      exp    = {
        validate(need(all(d$y > 0), "Exponential model needs all y > 0."))
        lm(log(y) ~ x, d)
      },
      loess  = tryCatch(loess(y ~ x, d, span = input$span),
                        error = function(e) validate(need(FALSE,
                          "LOESS failed: try a larger span or more data."))),
      logistic = {
        validate(need(all(d$y %in% c(0, 1)), "Logistic model needs y values of only 0 or 1."))
        glm(y ~ x, data = d, family = binomial)
      }
    )

    grid <- data.frame(x = seq(min(d$x), max(d$x), length.out = 200))
    cur  <- fit_curve(m, grid, input$level)

    if (input$type == "exp") {   # back-transform to the original y scale
      cols <- intersect(c("fit", "ci_lwr", "ci_upr", "pi_lwr", "pi_upr"), names(cur))
      cur[cols] <- lapply(cur[cols], exp)
    }
    list(model = m, curve = cur, data = d)
  })

  output$fit_plot <- renderPlot({
    f <- fit(); cur <- f$curve
    p <- ggplot(cur, aes(x, fit))
    if (input$show_pi && "pi_lwr" %in% names(cur))
      p <- p + geom_ribbon(aes(ymin = pi_lwr, ymax = pi_upr), alpha = 0.12)
    if (input$show_ci)
      p <- p + geom_ribbon(aes(ymin = ci_lwr, ymax = ci_upr), alpha = 0.25)
    p + geom_line(linewidth = 1.1, colour = "#2c6fbb") +
      geom_point(data = f$data, aes(x, y), size = 2.5, alpha = 0.8) +
      labs(x = "x", y = "y", title = "Fitted regression") +
      theme_minimal(base_size = 14)
  })

  output$curve_tbl <- renderTable(head(fit()$curve, 15), digits = 4)

  output$resid_plot <- renderPlot({
    dg <- diagnostics_data(fit()$model)
    ggplot(dg, aes(fitted, resid)) +
      geom_point(size = 2.5) + geom_hline(yintercept = 0, linetype = 2) +
      labs(title = "Residuals vs fitted", x = "Fitted", y = "Residual") +
      theme_minimal(base_size = 14)
  })

  output$qq_plot <- renderPlot({
    dg <- diagnostics_data(fit()$model)
    validate(need("qq_sample" %in% names(dg), "Q-Q plot not available for LOESS."))
    ggplot(dg, aes(qq_theoretical, qq_sample)) +
      geom_point(size = 2.5) + geom_abline(slope = 1, intercept = 0, linetype = 2) +
      labs(title = "Normal Q-Q (standardized residuals)",
           x = "Theoretical quantiles", y = "Sample quantiles") +
      theme_minimal(base_size = 14)
  })

  output$summ     <- renderPrint(summary(fit()$model))
  output$data_tbl <- renderTable(dat(), digits = 4)

  output$dl_curve <- downloadHandler(
    filename = function() "regression_curve_data.csv",
    content  = function(file) write.csv(fit()$curve, file, row.names = FALSE)
  )
  output$dl_diag <- downloadHandler(
    filename = function() "regression_diagnostics.csv",
    content  = function(file) write.csv(diagnostics_data(fit()$model), file, row.names = FALSE)
  )
}

shinyApp(ui, server)