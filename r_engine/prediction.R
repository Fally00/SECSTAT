
library(shiny)

# ---------------------------------------------------------------------
# Demo data (used until the user uploads their own CSV)
# ---------------------------------------------------------------------
set.seed(123)
n <- 200
demo <- data.frame(
  Investment = round(runif(n, 10, 100), 1),
  Duration   = round(runif(n, 3, 36)),
  TeamSize   = sample(2:30, n, replace = TRUE),
  Sector     = factor(sample(c("Health", "Education", "Energy"), n, replace = TRUE))
)
demo$Impact <- 5 + 0.6 * demo$Investment + 0.8 * demo$Duration +
  0.4 * demo$TeamSize +
  ifelse(demo$Sector == "Health", 8, ifelse(demo$Sector == "Energy", 4, 0)) +
  rnorm(n, sd = 6)
demo <- demo[, c("Impact", "Investment", "Duration", "TeamSize", "Sector")]

# ---------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------
ui <- fluidPage(
  titlePanel("Impact Predictor"),
  sidebarLayout(
    sidebarPanel(
      h4("1. Data & model"),
      fileInput("file", "Upload CSV (optional - demo data used otherwise)",
                accept = ".csv"),
      selectInput("response", "Response variable (to predict)", choices = NULL),
      selectizeInput("predictors", "Predictors", choices = NULL, multiple = TRUE),
      sliderInput("level", "Interval confidence level",
                  min = 0.80, max = 0.99, value = 0.95, step = 0.01),
      hr(),
      h4("2. Enter your inputs"),
      uiOutput("input_fields"),
      actionButton("go", "Predict", class = "btn-primary")
    ),
    mainPanel(
      uiOutput("warning"),
      h4("Prediction"),
      tableOutput("pred_table"),
      textOutput("pred_text"),
      plotOutput("pred_plot", height = "260px"),
      h4("Model summary"),
      verbatimTextOutput("model_summary")
    )
  )
)

# ---------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------
server <- function(input, output, session) {

  # ---- data ----
  raw <- reactive({
    if (is.null(input$file)) {
      demo
    } else {
      read.csv(input$file$datapath, stringsAsFactors = TRUE)
    }
  })

  observeEvent(raw(), {
    d <- raw()
    nums <- names(d)[sapply(d, is.numeric)]
    updateSelectInput(session, "response", choices = nums, selected = nums[1])
  })

  observeEvent(list(raw(), input$response), {
    d <- raw()
    req(input$response, input$response %in% names(d))
    cand <- setdiff(names(d), input$response)
    updateSelectizeInput(session, "predictors", choices = cand, selected = cand)
  })

  # ---- model ----
  model <- reactive({
    d <- raw()
    req(input$response, length(input$predictors) > 0,
        input$response %in% names(d),
        all(input$predictors %in% names(d)),
        !(input$response %in% input$predictors))
    f <- reformulate(input$predictors, response = input$response)
    lm(f, data = d)
  })

  output$model_summary <- renderPrint({
    m <- model()
    print(summary(m))
  })

  # ---- dynamic input fields (one per predictor) ----
  output$input_fields <- renderUI({
    d <- raw()
    req(length(input$predictors) > 0, all(input$predictors %in% names(d)))
    lapply(seq_along(input$predictors), function(i) {
      p <- input$predictors[i]
      x <- d[[p]]
      id <- paste0("x_", i)
      if (is.numeric(x)) {
        numericInput(
          id,
          label = sprintf("%s (observed range: %s to %s)", p,
                          signif(min(x, na.rm = TRUE), 4),
                          signif(max(x, na.rm = TRUE), 4)),
          value = signif(median(x, na.rm = TRUE), 4)
        )
      } else {
        selectInput(id, label = p, choices = levels(factor(x)))
      }
    })
  })

  # ---- build new data from the user's inputs ----
  newdata <- eventReactive(input$go, {
    d <- raw()
    vals <- lapply(seq_along(input$predictors), function(i) {
      p <- input$predictors[i]
      v <- input[[paste0("x_", i)]]
      validate(need(!is.null(v) && !(is.numeric(v) && is.na(v)),
                    paste("Please enter a value for", p)))
      if (is.numeric(d[[p]])) as.numeric(v) else factor(v, levels = levels(factor(d[[p]])))
    })
    names(vals) <- input$predictors
    as.data.frame(vals, check.names = FALSE)
  })

  # ---- predictions with confidence & prediction intervals ----
  result <- reactive({
    m  <- model()
    nd <- newdata()
    pi <- predict(m, newdata = nd, interval = "prediction", level = input$level)
    ci <- predict(m, newdata = nd, interval = "confidence", level = input$level)
    data.frame(
      Prediction  = pi[, "fit"],
      PI_Lower    = pi[, "lwr"],
      PI_Upper    = pi[, "upr"],
      Mean_CI_Lower = ci[, "lwr"],
      Mean_CI_Upper = ci[, "upr"]
    )
  })

  output$pred_table <- renderTable({
    r <- result()
    colnames(r) <- c("Predicted value",
                     sprintf("%d%% Prediction interval (lower)", round(input$level * 100)),
                     sprintf("%d%% Prediction interval (upper)", round(input$level * 100)),
                     sprintf("%d%% CI for mean (lower)", round(input$level * 100)),
                     sprintf("%d%% CI for mean (upper)", round(input$level * 100)))
    r
  }, digits = 3)

  output$pred_text <- renderText({
    r <- result()
    sprintf(paste0("Predicted %s = %.2f. A single new observation with these inputs is expected ",
                   "to fall between %.2f and %.2f with %d%% confidence."),
            input$response, r$Prediction, r$PI_Lower, r$PI_Upper,
            round(input$level * 100))
  })

  # ---- extrapolation warning ----
  output$warning <- renderUI({
    req(input$go > 0)
    d  <- raw()
    nd <- newdata()
    out <- character(0)
    for (p in names(nd)) {
      if (is.numeric(d[[p]])) {
        rng <- range(d[[p]], na.rm = TRUE)
        if (nd[[p]] < rng[1] || nd[[p]] > rng[2])
          out <- c(out, sprintf("%s = %s is outside the training range (%s to %s)",
                                p, nd[[p]], signif(rng[1], 4), signif(rng[2], 4)))
      }
    }
    if (length(out))
      div(style = "color:#8a4b00; background:#fff3cd; padding:8px; border-radius:6px;",
          strong("Extrapolation warning: "), paste(out, collapse = "; "),
          ". Predictions may be unreliable.")
  })

  # ---- plot: point estimate with both intervals ----
  output$pred_plot <- renderPlot({
    r <- result()
    xl <- range(c(r$PI_Lower, r$PI_Upper)) 
    plot(NA, xlim = xl, ylim = c(0.5, 2.5), yaxt = "n", ylab = "",
         xlab = input$response, main = "Prediction with intervals")
    axis(2, at = c(1, 2), labels = c("Prediction\ninterval", "CI for mean"), las = 1)
    segments(r$PI_Lower, 1, r$PI_Upper, 1, lwd = 4, col = "steelblue")
    segments(r$Mean_CI_Lower, 2, r$Mean_CI_Upper, 2, lwd = 4, col = "darkorange")
    abline(v = r$Prediction, lty = 2, col = "red")
    points(r$Prediction, 1.5, pch = 19, cex = 1.8, col = "red")
  })
}

shinyApp(ui, server)